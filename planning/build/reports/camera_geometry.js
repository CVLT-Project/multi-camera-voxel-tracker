'use strict';

// Offline design audit only. Nominal pinhole geometry is not camera calibration
// or evidence that the physical sensor/Pi meets the optical/timing limits.
const dot = (a, b) => a.reduce((s, v, i) => s + v * b[i], 0);
const sub = (a, b) => a.map((v, i) => v - b[i]);
const cross = (a, b) => [a[1]*b[2]-a[2]*b[1], a[2]*b[0]-a[0]*b[2], a[0]*b[1]-a[1]*b[0]];
const unit = a => a.map(v => v / Math.hypot(...a));
const degrees = r => r * 180 / Math.PI;
const angle = (a, b) => Math.acos(Math.max(-1, Math.min(1, dot(unit(a), unit(b)))));
function corners(marker, half) {
  return [[-1,-1],[1,-1],[1,1],[-1,1]].map(([u,v]) =>
    marker.center_mm.map((x,i) => x + half*u*marker.right[i] + half*v*marker.down[i]));
}
function minimumWidth(poly) {
  return Math.min(...poly.map((a,i) => {
    const b=poly[(i+1)%poly.length], dx=b[0]-a[0], dy=b[1]-a[1], length=Math.hypot(dx,dy);
    const values=poly.map(p => (-dy*p[0]+dx*p[1])/length);
    return Math.max(...values)-Math.min(...values);
  }));
}
function audit(profile, reference) {
  const setup=profile.installation, image=profile.image, nominal=profile.hardware.nominal_optics;
  const focal=nominal.focal_length_mm / (nominal.pixel_pitch_um/1000) /
    profile.hardware.sensor_mode.binning[0] * image.width_px / profile.hardware.sensor_mode.output_size_px[0];
  const cx=(image.width_px-1)/2, cy=(image.height_px-1)/2;
  const th=image.width_px/(2*focal), tv=image.height_px/(2*focal);
  const frames=profile.calibration.camera_positions_mm.map(C => {
    const f=unit(sub(profile.calibration.look_at_mm,C)), r=unit(cross(f,[0,0,1]));
    return {C,f,r,u:unit(cross(r,f))};
  });
  function project(P,F) {
    const q=sub(P,F.C), z=dot(q,F.f);
    return [cx+focal*dot(q,F.r)/z, cy-focal*dot(q,F.u)/z, z];
  }
  function visible(P,F,margin=0) {
    const [x,y,z]=project(P,F);
    return z>0 && x>=margin && x<=image.width_px-1-margin && y>=margin && y<=image.height_px-1-margin;
  }
  function requireCondition(ok,message) { if(!ok) throw new Error('Geometry: '+message); }
  const cameras=frames.map((F,id) => {
    const distance=Math.hypot(...sub(F.C,setup.rest_position_mm));
    requireCondition(distance+setup.distance_measurement_uncertainty_max_mm<=setup.maximum_camera_to_rest_ball_mm, 'camera '+id+' exceeds 750 mm lens-to-rest-centre limit including measurement allowance');
    let h=0,v=0,minPixels=Infinity;
    for(let ri=0;ri<=60;ri++) {
      const radius=setup.maximum_horizontal_deflection_mm*ri/60;
      const z=setup.pivot_mm[2]-Math.sqrt(setup.pendulum_length_mm**2-radius**2);
      for(let ai=0;ai<720;ai++) {
        const a=ai*Math.PI/360;
        const P=[setup.rest_position_mm[0]+radius*Math.cos(a),setup.rest_position_mm[1]+radius*Math.sin(a),z];
        const q=sub(P,F.C), depth=dot(q,F.f), x=dot(q,F.r), y=dot(q,F.u), ballRadius=setup.ball_diameter_mm/2;
        h=Math.max(h,Math.abs(Math.atan2(x,depth))+Math.asin(ballRadius/Math.hypot(x,depth)));
        v=Math.max(v,Math.abs(Math.atan2(y,depth))+Math.asin(ballRadius/Math.hypot(y,depth)));
        minPixels=Math.min(minPixels,setup.ball_diameter_mm*focal/depth);
      }
    }
    requireCondition(Math.tan(h)<=.9*th && Math.tan(v)<=.9*tv, 'camera '+id+' clips the complete ball envelope or 10% image reserve');
    requireCondition(minPixels>=image.minimum_ball_diameter_px,'camera '+id+' ball is below pixel-size target');
    const readable=setup.markers.filter(m => corners(m,m.coded_square_mm/2+m.white_margin_mm).every(P=>visible(P,F,2)) &&
      minimumWidth(corners(m,m.coded_square_mm/2).map(P=>project(P,F)))>=image.minimum_marker_short_side_px);
    const markerCounts=Object.fromEntries(['floor','xwall','ywall'].map(plane=>[plane,readable.filter(m=>m.plane===plane).length]));
    requireCondition(Object.values(markerCounts).filter(n=>n>=profile.calibration.minimum_complete_markers_per_plane).length>=profile.calibration.minimum_planes,
      'camera '+id+' has insufficient complete markers on two planes');
    return {id,distance_to_rest_mm:distance,required_ball_fov_deg:[degrees(2*h),degrees(2*v)],minimum_ball_diameter_px:minPixels,complete_readable_markers:markerCounts};
  });
  for(const marker of setup.markers) for(const P of corners(marker,marker.coded_square_mm/2+marker.white_margin_mm))
    requireCondition(P.every((x,i)=>x>=0 && x<=setup.cube_size_mm[i]),'marker '+marker.id+' extends outside its panel');
  const panels={floor:0,xwall:0,ywall:0};
  for(const scan of setup.galvo_scan_points) {
    panels[scan.plane]++;
    const P=scan.position_mm;
    requireCondition(P.every((x,i)=>x>=0 && x<=setup.cube_size_mm[i]),'scan point outside cube');
    requireCondition(frames.filter(F=>visible(P,F,5)).length>=2,'scan point not visible to two cameras: '+P);
    for(const m of setup.markers.filter(m=>m.plane===scan.plane)) {
      const q=sub(P,m.center_mm), margin=m.coded_square_mm/2+m.white_margin_mm+10;
      requireCondition(Math.abs(dot(q,m.right))>=margin || Math.abs(dot(q,m.down))>=margin,'scan point overlaps marker pad: '+P);
    }
  }
  requireCondition(Object.values(panels).every(n=>n===25),'expected 25 scan points per panel');
  for(const P of [...setup.arming_check_points_mm,...reference.static_positions_mm])
    requireCondition(frames.filter(F=>visible(P,F,5)).length>=2,'check/reference position not seen by two cameras: '+P);
  for(const P of reference.static_positions_mm) {
    const complete=frames.filter(F=>{
      const q=sub(P,F.C),z=dot(q,F.f),x=dot(q,F.r),y=dot(q,F.u),radius=setup.ball_diameter_mm/2;
      const h=Math.abs(Math.atan2(x,z))+Math.asin(radius/Math.hypot(x,z));
      const v=Math.abs(Math.atan2(y,z))+Math.asin(radius/Math.hypot(y,z));
      return z>0 && Math.tan(h)<.95*th && Math.tan(v)<.95*tv && 2*radius*focal/z>=image.minimum_ball_diameter_px;
    }).length;
    requireCondition(complete>=2,'complete reference ball not seen at adequate size by two cameras: '+P);
  }
  const axis=sub(setup.galvo_look_at_mm,setup.galvo_position_mm);
  let maxAngle=0;
  for(const x of [0,setup.cube_size_mm[0]]) for(const y of [0,setup.cube_size_mm[1]]) for(const z of [0,setup.cube_size_mm[2]])
    maxAngle=Math.max(maxAngle,angle(axis,sub([x,y,z],setup.galvo_position_mm)));
  const requiredHalf=degrees(maxAngle)/.9;
  requireCondition(requiredHalf<=setup.galvo_usable_half_angle_target_deg,'galvo cannot contain cube with 10% angle reserve');
  return {status:'PASS - nominal geometry only; no physical qualification',sampling:'61 radial samples x 720 azimuths per camera; complete 25 mm ball radius included',
    nominal_focal_length_px:focal,nominal_pinhole_fov_deg:[degrees(2*Math.atan(th)),degrees(2*Math.atan(tv))],cameras,
    scan_points:panels,reference_positions:reference.static_positions_mm.length,
    galvo_corner_half_angle_deg:degrees(maxAngle),galvo_required_half_angle_with_reserve_deg:requiredHalf};
}
module.exports={audit};

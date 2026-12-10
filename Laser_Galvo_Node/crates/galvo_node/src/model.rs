use crate::protocol::Target;

#[derive(Clone, Copy, Debug, PartialEq)]
pub struct CubeLimit {
    pub half_width: f64,
}

impl Default for CubeLimit {
    fn default() -> Self {
        Self { half_width: 1.0 }
    }
}

#[derive(Clone, Copy, Debug, PartialEq)]
pub struct AxisModel {
    pub center: f64,
    pub scale: f64,
    pub min: f64,
    pub max: f64,
}

impl Default for AxisModel {
    fn default() -> Self {
        Self {
            center: 0.0,
            scale: 1.0,
            min: -1.0,
            max: 1.0,
        }
    }
}

#[derive(Clone, Copy, Debug, Default, PartialEq)]
pub struct GalvoModel {
    pub cube: CubeLimit,
    pub x: AxisModel,
    pub y: AxisModel,
}

#[derive(Clone, Copy, Debug, PartialEq)]
pub struct ClampedTarget {
    pub original: Target,
    pub target: Target,
    pub was_clamped: bool,
}

impl GalvoModel {
    pub fn apply(&self, target: &Target) -> Result<ClampedTarget, String> {
        if !target.x.is_finite() || !target.y.is_finite() {
            return Err("invalid target: x and y must be finite".to_string());
        }

        let half_width = self.cube.half_width.max(0.0);
        let (x_cube, x_cube_clamped) = clamp_to_half_width(target.x, half_width);
        let (y_cube, y_cube_clamped) = clamp_to_half_width(target.y, half_width);
        let (x_out, x_axis_clamped) = self.project_axis(x_cube, self.x)?;
        let (y_out, y_axis_clamped) = self.project_axis(y_cube, self.y)?;

        let out = Target {
            x: x_out,
            y: y_out,
            laser: target.laser,
            epoch: target.epoch,
            sent_ns: target.sent_ns,
        };

        Ok(ClampedTarget {
            original: *target,
            target: out,
            was_clamped: x_cube_clamped || y_cube_clamped || x_axis_clamped || y_axis_clamped,
        })
    }

    fn project_axis(&self, value: f64, axis: AxisModel) -> Result<(f64, bool), String> {
        if !axis.center.is_finite() || !axis.scale.is_finite() {
            return Err("invalid galvo model: axis parameters must be finite".to_string());
        }
        let projected = (value - axis.center) * axis.scale;
        if !projected.is_finite() {
            return Err("invalid galvo model: projected coordinate is not finite".to_string());
        }

        let min = axis.min.min(axis.max);
        let max = axis.max.max(axis.min);
        let out = projected.clamp(min, max);
        Ok((out, projected != out))
    }
}

fn clamp_to_half_width(value: f64, half_width: f64) -> (f64, bool) {
    let out = value.clamp(-half_width, half_width);
    (out, out != value)
}

#[cfg(test)]
mod tests {
    use super::*;

    #[test]
    fn default_model_clamps_a_target_to_the_cube() {
        let model = GalvoModel::default();
        let target = Target {
            x: 4.0,
            y: -9.0,
            laser: true,
            epoch: 3,
            sent_ns: 10,
        };
        let clamped = model.apply(&target).unwrap();
        assert_eq!(clamped.target.x, 1.0);
        assert_eq!(clamped.target.y, -1.0);
        assert!(clamped.was_clamped);
    }

    #[test]
    fn model_rejects_non_finite_targets() {
        let target = Target {
            x: f64::NAN,
            y: 0.0,
            laser: true,
            epoch: 3,
            sent_ns: 10,
        };
        assert!(GalvoModel::default().apply(&target).is_err());
    }

    #[test]
    fn model_projects_offset_and_scale() {
        let model = GalvoModel {
            cube: CubeLimit { half_width: 10.0 },
            x: AxisModel {
                center: 2.0,
                scale: 0.25,
                min: -1.0,
                max: 1.0,
            },
            ..Default::default()
        };
        let target = Target {
            x: 3.0,
            y: 0.0,
            laser: true,
            epoch: 3,
            sent_ns: 10,
        };
        let clamped = model.apply(&target).unwrap();
        assert_eq!(clamped.target.x, 0.25);
        assert_eq!(clamped.target.y, 0.0);
    }
}

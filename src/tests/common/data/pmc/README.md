Recorded-format `pmc` answers (linuxptp, `GET TIME_STATUS_NP` / `GET PORT_DATA_SET`) for the ClockStatus tests.
The format is [estimated] from the linuxptp source and documentation; it is checked against a real ptp4l on the Pi in S2.
One folder per case; `fake_pmc.py` answers each `GET <ID>` with the file `<ID>` of the case folder named in a small text file passed as its argument.

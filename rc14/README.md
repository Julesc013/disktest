# Offline RC14 development

These are synthetic engineering cases for [W14-01 and W14-02](../TODO.md). There is no device executor, product launcher, production policy or permission to run on hardware. The [four traces](checks/test_journeys.py) describe externally observable choices. The bench models tiny durable samples in memory and larger transfers symbolically. Thresholds in [trial.json](checks/trial.json) are invented test inputs for Q1–Q3 and have no workshop authority.

From the repository root run the following command with a standard Python interpreter.

```sh
python3 -IB -m unittest discover -s rc14/checks -t . -v
```

The [earlier design examples](../docs/0.9.0/rc14/ACCEPTANCE.md) remain independent. A01 compares an approved sample before the zero. A02 is the regression with a temporary label. It must reach an independent raw read once safe. A03 separately exercises an eight-block gap in a full zero and a one-block read incident at 11 TB. A04 loses the original permission and only monitors the returning drive. Both a mid-run change of identity and a missing write barrier must prevent PASS.

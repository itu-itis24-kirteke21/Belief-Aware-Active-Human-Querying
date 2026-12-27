# A Human-in-the-loop Confidence-Aware Failure Recovery Framework for Modular Robot Policies

![workflow](https://github.com/empriselab/modular-query/actions/workflows/ci.yml/badge.svg)

Simulation framework implementation for the paper [**A Human-in-the-loop Confidence-Aware Failure Recovery Framework for Modular Robot Policies**](https://emprise.cs.cornell.edu/modularhil/).

[Project Website](https://emprise.cs.cornell.edu/modularhil/) | [Paper](https://arxiv.org/abs/2602.10289)

## Requirements

- Python 3.11+
- Tested on MacOS Catalina

## Installation

1. Recommended: create and source a virtualenv.
2. `pip install -e ".[develop]"`
3. `python -m amplpy.modules install coin -q`


## 🚀 Quick Start

To generate the main paper plot (Fig. 4):

**1. Running simulation experiments:**
```bash
python experiments/run_experiment.py --variant all_variants
```

**2. Create data directory:**
```bash
mkdir -p experiments/results/[data_dir]
mv experiments/results/* experiments/results/[data_dir]
```

**3. Create dataframes:**
```bash
python experiments/pickles_to_df.py --data_dir experiments/results/[data_dir]
```

Note - you will need to run steps 1-3 _8_ times in total, one for each of the configurations
in the `main()` method of `experiments/run_experiment.py`, where the required `[data_dir]` values
are written in the comments.

**Generate main paper plot (Fig. 4):**
```bash
python experiments/plot_unified_grid.py --output_dir [output_dir]
```

**Generate appendix plots**

```bash
python experiments/plot_appendix_ivs.py --output_dir [output_dir]
python experiments/plot_appendix_module_heterogeneity.py --output_dir [output_dir]
```


## Live demo (YZV406E course project)

A Streamlit page runs two methods side by side in the Boolean recovery
benchmark. Choose **Fetch physics** in the same app to watch paired MuJoCo
grasp attempts and explore the physical A/B/C pilot. See
[demo/README.md](demo/README.md).

## Fetch grasp-and-lift pilot

The physical benchmark tests whether audited human position suggestions
improve recovery costs. The three arms use audit labels, discard the same
labels, or skip audits. Install the optional physics dependencies and run
the paired pilot from the repository root:

```sh
python -m pip install -e ".[fetch]"
python -m experiments.fetch_abc --output experiments/results/fetch-abc-pilot
```

The [pilot protocol and recorded results](docs/fetch_abc/README.md) describe
the observations, scoring, and scope.

## 📚 Citation
```bibtex
@inproceedings{banerjee2026modularhil,
      author    = {Banerjee, Rohan and Palempalli, Krishna and Yang, Bohan and Fang, Jiaying and Abdullah, Alif and Silver, Tom and Dean, Sarah and Bhattacharjee, Tapomayukh},
      title     = {A Human-in-the-Loop Confidence-Aware Failure Recovery Framework for Modular Robot Policies},
      booktitle = {Proceedings of the ACM/IEEE International Conference on Human-Robot Interaction (HRI)},
      year      = {2026},
}
```

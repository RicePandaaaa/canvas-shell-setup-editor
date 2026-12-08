# Overview

This repository is originally made as a way to more quickly set up Canvas shells for the following semester as part of my job at Texas A&M, but the process has a general template outlined in this repository. Feel free to clone/fork this repository and apply your own changes as need be.

## Set-up

With `uv`:

```bash
uv sync
```

With `pip` (Windows):

```bash
python -m venv .venv && .venv\Scripts\activate
pip install -e .
```

With `pip` (Linux, MacOS):

```bash
python -m venv .venv && source .venv/bin/activate
pip install -e .
```

## AI Usage

Generative AI was used to help quickly find information and to generate code, both "from scratch" and as edits to code I wrote myself. Regardless, the code so far is verified and reviewed by me to the best of my extent. I have yet to try this code on an actual Canvas shell (waiting on practice shell).
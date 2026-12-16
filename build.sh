set -eu
python3 -m pip install --target .tools uv
.tools/bin/uv venv --python 3.12 --clear .venv
.tools/bin/uv pip install --python .venv/bin/python -r requirements.txt

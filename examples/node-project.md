# Check a Node.js project

Run these commands from the snarDoctor checkout with Python 3.11 or newer.
The sample contract names Node.js and npm, two project files and an environment
variable. It checks for the variable without printing its value.

Create a disposable project with just the package manifest.

```sh
python -c "from pathlib import Path; p = Path('demo-node'); p.mkdir(); (p / 'package.json').write_text('{}', encoding='utf-8')"
python -m snardoctor doctor --project demo-node --config examples/node-project.toml
```

The command exits with status 1. One expected line is

```text
[FAIL] file.src/index.js: Required file missing or outside project — Check the project setup instructions.
```

Create the missing file and run the check with a synthetic environment value.

```sh
python -c "from pathlib import Path; p = Path('demo-node/src'); p.mkdir(); (p / 'index.js').touch()"
DEMO_MODE=local python -m snardoctor doctor --project demo-node --config examples/node-project.toml
```

With Node.js and npm on your path, the second run exits with status 0.
The check does not install dependencies or execute project code.

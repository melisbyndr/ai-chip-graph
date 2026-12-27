# Turn on the daily update

Three free accounts, no card. About 15 minutes.

1. **GitHub.** Create an empty public repository named `ai-chip-graph` and push this folder to it.
2. **Workflows.** On GitHub choose *Add file → Create new file*, name it `.github/workflows/daily.yml` and paste [daily.yml](daily.yml). Do the same with [tests.yml](tests.yml).
3. **Groq.** Create an API key at [console.groq.com](https://console.groq.com/keys).
4. **Neo4j Aura.** Create a free instance at [console.neo4j.io](https://console.neo4j.io) and keep the credentials file it offers. It is shown once.
5. **Secrets.** In the repository open *Settings → Secrets and variables → Actions* and add:

   | Name | Value |
   | --- | --- |
   | `GROQ_API_KEY` | the Groq key |
   | `NEO4J_URI` | starts with `neo4j+s://` |
   | `NEO4J_USERNAME` | from the credentials file |
   | `NEO4J_PASSWORD` | from the credentials file |

6. **Site.** Open *Settings → Pages*, choose *Deploy from a branch*, then `main` and `/docs`.
7. **First run.** Open *Actions → Update the graph → Run workflow*.

Without the Neo4j secrets the graph and the site still update. Only the Neo4j step is skipped.

Aura pauses a free database after three days without use. GitHub stops scheduled workflows in a public repository after 60 days without activity. The daily commit and the daily load prevent both while the update keeps running.

## Updating the libraries

GitHub installs the exact versions in `requirements.lock` and `requirements-dev.lock`. To renew them, with a date about two weeks ago:

```
uv pip compile pyproject.toml setup/build.in --python-version 3.12 --python-platform linux --generate-hashes --exclude-newer DATE -o requirements.lock
uv pip compile pyproject.toml setup/build.in --extra dev -c requirements.lock --python-version 3.12 --python-platform linux --generate-hashes --exclude-newer DATE -o requirements-dev.lock
```

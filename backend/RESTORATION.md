# Backend source recovery

The public 1.96.3 main tree omitted the backend packages. The models,
reference_data, routers and services directories were recovered from
[n0mad1k/isaac dev 1.86.2](https://github.com/n0mad1k/isaac/tree/3c303ff12b9e6974321cbc8544dc5d2ce6bb8a4e/backend).
The entry point, configuration and requirements started from 1.96.3.
The fork has since updated these files and now tests on Python 3.15.

Local adaptations cover task lists, the startup encryption probe and the
file-based admin key commands. A key file (default data/secret.key) takes
precedence over SECRET_KEY in the environment or backend/.env. Remote secret
providers are unsupported. The older scheduler has no app binding, so the
admin health endpoint cannot report CalDAV sync freshness.

Run `python -m unittest discover -s tests` from backend/ with the project
requirements installed. This checks startup with temporary SQLite storage.
Back up existing databases and keys before deployment. Full API parity
with 1.96.3 and upgrades from existing installations are unverified.

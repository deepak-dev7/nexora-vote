from pathlib import Path

from PyInstaller.utils.hooks import collect_data_files, collect_submodules, copy_metadata

root = Path(SPECPATH).resolve().parent
datas = [
    (str(root / "app" / "templates"), "app/templates"),
    (str(root / "app" / "static"), "app/static"),
    (str(root / "migrations" / "alembic.ini"), "migrations"),
    (str(root / "migrations" / "env.py"), "migrations"),
    (str(root / "migrations" / "versions" / "*.py"), "migrations/versions"),
    (str(root / "models" / "*.onnx"), "models"),
    (str(root / "models" / "*.LICENSE"), "models"),
    (str(root / "LICENSE"), "."),
    (str(root / "docs" / "THIRD_PARTY.md"), "docs"),
]
datas += collect_data_files("tzdata")
for package in ("Flask", "Flask-Login", "Flask-Migrate", "Flask-SQLAlchemy", "Flask-WTF",
                "SQLAlchemy", "alembic", "cryptography", "opencv-python-headless", "numpy",
                "Pillow", "reportlab", "waitress", "tzdata", "python-dotenv"):
    datas += copy_metadata(package)

application = Analysis(
    [str(root / "run.py")], pathex=[str(root)], datas=datas,
    hiddenimports=["logging.config", "sqlite3", "sqlalchemy.dialects.sqlite.pysqlite"] + collect_submodules("alembic.ddl"),
    excludes=["pytest", "playwright", "pypdf", "tkinter"],
)
archive = PYZ(application.pure)
program = EXE(archive, application.scripts, [], exclude_binaries=True, name="NEXORA Vote",
              console=True, upx=False)
bundle = COLLECT(program, application.binaries, application.datas, upx=False, name="NEXORA Vote")

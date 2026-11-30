from pathlib import Path

backend = Path(SPECPATH).parent
analysis = Analysis(
    [str(backend / "packaging" / "unidesk_backend.py")],
    pathex=[str(backend)],
    datas=[
        (str(backend / "alembic.ini"), "."),
        (str(backend / "migrations" / "env.py"), "migrations"),
        (str(backend / "migrations" / "versions" / "*.py"), "migrations/versions"),
    ],
    hiddenimports=["uvicorn.loops.asyncio", "uvicorn.protocols.http.h11_impl", "uvicorn.lifespan.on"],
)
pyz = PYZ(analysis.pure)
exe = EXE(pyz, analysis.scripts, [], exclude_binaries=True, name="unidesk-backend",
          console=True, upx=False)
bundle = COLLECT(exe, analysis.binaries, analysis.datas, name="unidesk-backend", upx=False)

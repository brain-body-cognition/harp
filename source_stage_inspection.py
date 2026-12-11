"""Internal inspection of original HARP source staging; never a public reader.

The historical source adapters still emit their native stage tables. Inspect
those exact tables before building a HaRD release; never create compatibility
aliases or open a HaRD release through this class.
"""
from pathlib import Path
import duckdb
from catalogue import _SignalReader

class SourceStageInspection(_SignalReader):
    def __init__(self, root):
        self.root=Path(root).resolve()
        if (self.root/"native-manifest.json").exists():
            raise ValueError("Use Archive for canonical HaRD releases")
        self.remote=False
        self.waveform_base=None
        db=self.root/"resp_archive.duckdb"
        if db.is_file():
            self.db=duckdb.connect(str(db),read_only=True)
            self.db.execute("SET VARIABLE resp_archive_root = ?",[str(self.root)])
        else:
            self.db=duckdb.connect()
        existing={x[0] for x in self.db.execute("SHOW TABLES").fetchall()}
        for p in (self.root/"parquet").glob("*.parquet"):
            if p.stem not in existing:
                self.db.execute(f'CREATE TEMP VIEW "{p.stem}" AS SELECT * FROM read_parquet(' + "'" + str(p).replace("'","''") + "')")
        for p in (self.root/"supplementary").glob("*/trials_extra.parquet"):
            name=f"trials_extra_{p.parent.name}"
            if name not in existing:
                self.db.execute(f'CREATE TEMP VIEW "{name}" AS SELECT * FROM read_parquet(' + "'" + str(p).replace("'","''") + "')")

    def source_citation(self, run_id):
        return self.db.execute(
            "SELECT r.dataset,d.licence,d.citation FROM runs r JOIN datasets d USING(dataset) "
            "WHERE run_id=?",[run_id]).fetchone()

    def events_for_run(self, run_id):
        return self.db.execute(
            "SELECT onset_s AS onset,duration_s AS duration,kind AS trial_type "
            "FROM events WHERE run_id=?",[run_id]).df()

    def source_citations(self):
        return dict(self.db.execute("SELECT dataset,citation FROM datasets ORDER BY dataset").fetchall())

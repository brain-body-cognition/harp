"""Optional LabChart (.adicht) helper backed by adichtion with v27 comment support."""

from __future__ import annotations

from pathlib import Path

import numpy as np

from hard_data.readers.labchart import read_adicht, install_event_manager_patch

def channel_counts_and_scale(record, channel_index: int) -> tuple[np.ndarray, float, float, str]:
    """Return (native integer counts, scale, offset, unit) reproducing record.read() losslessly."""
    raw = np.asarray(record.read_raw(channel_index))
    vals = np.asarray(record.read(channel_index), dtype=np.float64)
    unit = record.value_label(channel_index) or "source units"
    finite = np.isfinite(vals)
    if raw.size and finite.any() and np.issubdtype(raw.dtype, np.integer):
        x = raw[finite].astype(np.float64)
        y = vals[finite]
        if np.unique(x).size > 1:
            scale, offset = (float(v) for v in np.polyfit(x, y, 1))
            if abs(offset) < 1e-12 * max(1.0, float(np.max(np.abs(y)))):
                offset = 0.0
        else:
            scale, offset = 0.0, float(y[0])
        max_err = float(np.max(np.abs(x * scale + offset - y)))
        tol = 1e-9 * max(1.0, float(np.max(np.abs(y))))
        if max_err <= tol:
            if raw.min() >= -32768 and raw.max() <= 32767:
                raw = raw.astype(np.int16)
            return raw, scale, offset, unit
    return vals.astype(np.float32), 1.0, 0.0, unit

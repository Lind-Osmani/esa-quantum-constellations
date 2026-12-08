# Official source provenance

The files in `original/` are preserved without modification. The local rover
dataset is also an exact copy of the official file.

| Local file | Official source | SHA-256 |
| --- | --- | --- |
| `original/constellations_udp.py` | <https://api.optimize.esa.int/media/problems/spoc-2-quantum-communications-constellations-quantum-communications-constellatio_BpXhIVq.py> | `88637e1f28009364f4bdfba3f0e4334162d281353cbb6b6a8863017d03c69131` |
| `original/constellations_description.md` | <https://raw.githubusercontent.com/esa/SpOC2/main/Quantum%20Communications%20Constellations/constellations_description.md> | `6d305a952fd245e3e6aa3f8db7f2cfce2e0589cca30fe3722eea143af9efec4a` |
| `data/spoc2/constellations/rovers.txt` | <https://api.optimize.esa.int/data/spoc2/constellations/rovers.txt> | `aeab692283f60b9d0fcd2db7af480f2572176811d0c3cfceabac5bd94c17cd08` |
| `original/submission_helper.py` | <https://api.optimize.esa.int/data/tools/submission_helper.py> | `50893af5c8da9014059b99243a7893054599c4c728c93803195e1a9b7e004a82` |

Cross-checks performed on 2026-12-08:

- The API evaluator is byte-identical to the ESA `SpOC2` repository copy at
  commit `0eeaa5f3944f2c70645815ef74c61b954f3c488f`.
- The API rover dataset is byte-identical to the ESA `SpOC2` repository copy;
  its latest file commit is `764c19b146e21ef19c2a91dd8c64fd67e7683d0c`.
- The rover dataset has exactly 100 rows and two numeric columns.

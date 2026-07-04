"""ContentVec encoder — pengganti fairseq (CLAUDE.md Fase 3 blocker).

RVC klasik load content encoder lewat fairseq. Fairseq nggak bisa di-install
di Windows/py3.11, jadi kita bungkus HubertModel transformers (ContentVec
'lengyue233/content-vec-best') biar API-nya DROP-IN sama yang dipanggil
pipeline: `model.extract_features(source, padding_mask, output_layer)`.
"""

from __future__ import annotations

import torch
import torch.nn as nn
from transformers import HubertModel

CONTENTVEC_ID = "lengyue233/content-vec-best"


class HubertWrapper(nn.Module):
    """Bungkus HubertModel transformers biar mimic fairseq hubert RVC."""

    def __init__(self, model_id: str = CONTENTVEC_ID):
        super().__init__()
        self.model = HubertModel.from_pretrained(model_id)
        self.model.eval()

    @torch.no_grad()
    def extract_features(self, source, padding_mask=None, output_layer: int = 12):
        """source: (1, T) float @16k. Return [feats] biar `logits[0]` jalan.

        v2 (model kita) pakai output_layer=12; v1 pakai 9. hidden_states[i]
        = output layer transformer ke-i (index 0 = embedding).
        """
        out = self.model(source, output_hidden_states=True)
        return [out.hidden_states[output_layer]]

    # final_proj cuma kepake v1 (256-dim). Model kita v2 → nggak dipanggil,
    # tapi disediain biar aman kalau ada yang manggil.
    def final_proj(self, x):
        return x

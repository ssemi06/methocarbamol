"""CPU inference for the released Parrot USPTO checkpoint and RXNFP SMILES tokenizer."""

import hashlib
import math
import json
import re

import torch
from rdkit import Chem
from torch import nn
from transformers import BertConfig, BertModel


# Token alphabet of the published rxnfp SMILES regex.
TOKEN = re.compile(
    r"(%\([0-9]{3}\)|\[[^\]]+\]|Br?|Cl?|[NOSPFIbcnosp]|\||\(|\)|\.|=|#|-|\+|\\|/|:|~|@|\?|>>?|\*|\$|%[0-9]{2}|[0-9])"
)


def tokens_to_ids(path, smiles, max_length):
    tokens = TOKEN.findall(smiles)
    if "".join(tokens) != smiles:
        raise ValueError(f"Unsupported SMILES token in {smiles}")
    vocab = {
        word: i
        for i, word in enumerate(
            (path / "vocab.txt").read_text(encoding="utf-8").splitlines()
        )
    }
    if len(tokens) + 2 > max_length:
        raise ValueError(f"Reaction exceeds model's {max_length}-token window.")
    return torch.tensor(
        [
            [
                vocab["[CLS]"],
                *[vocab.get(t, vocab["[UNK]"]) for t in tokens],
                vocab["[SEP]"],
            ]
        ]
    )


class ConditionModel(nn.Module):
    """Attention weights from Parrot are unnecessary for condition ranking."""

    def __init__(self, path, weights):
        super().__init__()
        cfg = BertConfig.from_pretrained(path)
        self.bert = BertModel(cfg)
        size, width = weights["tgt_tok_emb.embedding.weight"].shape
        self.width = width
        self.tgt_tok_emb = nn.Module()
        self.tgt_tok_emb.embedding = nn.Embedding(size, width)
        self.positional_encoding = nn.Module()
        self.positional_encoding.register_buffer(
            "pos_embedding",
            torch.zeros_like(weights["positional_encoding.pos_embedding"]),
        )
        layer = nn.TransformerDecoderLayer(width, 4, 256, dropout=0.1, batch_first=True)
        self.decoder = nn.TransformerDecoder(layer, 3, nn.LayerNorm(width))
        self.generator = nn.Linear(width, size)
        # The published checkpoint also retains the unused sequence-classification head.
        optional = {
            "classifier.weight",
            "classifier.bias",
            "bert.embeddings.position_ids",
            "bert.embeddings.token_type_ids",
        }
        parameters = {k: v for k, v in weights.items() if k not in optional}
        self.load_state_dict(parameters, strict=True)
        self.eval()

    @torch.inference_mode()
    def predict(self, path, reaction, labels):
        reactants, _, products = reaction.split(">")
        canonical = ">>".join(
            Chem.MolToSmiles(Chem.MolFromSmiles(x)) for x in (reactants, products)
        )
        ids = tokens_to_ids(path, canonical, 512)
        memory = self.bert(input_ids=ids).last_hidden_state
        beams = [([labels[1]["[BOS]"]], 0.0)]
        for width in [2, 3, 1, 3, 1]:
            updated = []
            for prefix, score in beams:
                target = torch.tensor([prefix])
                embedded = self.tgt_tok_emb.embedding(target) * math.sqrt(self.width)
                # The reference decoder receives a batch-first tensor but indexes its
                # positional buffer by the batch dimension. Reproduce batch size one.
                embedded = embedded + self.positional_encoding.pos_embedding[:1, :]
                mask = torch.triu(
                    torch.ones(len(prefix), len(prefix), dtype=torch.bool), diagonal=1
                )
                decoded = self.decoder(embedded, memory, tgt_mask=mask)
                logp = self.generator(decoded[0, -1]).log_softmax(dim=0)
                scores, words = logp.topk(width)
                updated.extend(
                    (prefix + [word], score + value)
                    for word, value in zip(words.tolist(), scores.tolist())
                )
            beams = updated
        slots = ["catalyst1", "solvent1", "solvent2", "reagent1", "reagent2"]
        top = []
        for rank, (prefix, score) in enumerate(
            sorted(beams, key=lambda beam: -beam[1])[:3], 1
        ):
            roles = dict(zip(slots, [labels[0][i] for i in prefix[1:]]))
            top.append(
                {
                    "rank": rank,
                    **roles,
                    "components": [s for s in roles.values() if s],
                    "score": score,
                }
            )
        return {"canonical_model_input": canonical, "top3": top}


def parrot_predictions(rows, cache):
    path = cache / "parrot-parameters"
    weights_path = path / "pytorch_model.bin"
    weights = torch.load(weights_path, map_location="cpu", weights_only=True)
    # The embedded dictionaries exactly match the authors' separate USPTO condition map.
    index_to_label, label_to_index = json.loads(
        (path / "config.json").read_text(encoding="utf-8")
    )["condition_label_mapping"]
    labels = ({int(k): v for k, v in index_to_label.items()}, label_to_index)
    torch.set_num_threads(2)
    model = ConditionModel(path, weights)
    # Check the CPU adapter against the course's public reference reaction and ranks.
    reference = "ClCC1CO1.Oc1cccc2ccccc12>>c1ccc2c(OCC3CO3)cccc2c1"
    control = model.predict(path, reference, labels)
    control["reference_reaction"] = reference
    control["expected_top3_scores"] = [-1.586, -2.1142, -2.4628]
    control["expected_solvents"] = ["O", "CC(C)=O", "CCC(C)=O"]
    control["max_abs_score_difference"] = max(
        abs(item["score"] - v)
        for item, v in zip(control["top3"], control["expected_top3_scores"])
    )
    if [r["solvent1"] for r in control["top3"]] != control[
        "expected_solvents"
    ] or control["max_abs_score_difference"] > 0.01:
        raise RuntimeError(
            f"Parrot CPU port did not reproduce reference output: {control}"
        )
    info = {
        "repository": "https://github.com/wangxr0526/Parrot",
        "revision": "0fb2325567e21011589641544e32427c8244e2a9",
        "checkpoint": "Parrot_train_in_USPTO_Condition_enhance",
        "weights_sha256": hashlib.sha256(weights_path.read_bytes()).hexdigest(),
        "config_sha256": hashlib.sha256(
            (path / "config.json").read_bytes()
        ).hexdigest(),
        "use_temperature": False,
        "inference": "Batch-one CPU port of USPTO inference, slotwise branching [2,3,1,3,1]",
        "course_reference_check": control,
    }
    return info, [
        dict(id=r["id"], **model.predict(path, r["reaction_smiles"], labels))
        for r in rows
    ]

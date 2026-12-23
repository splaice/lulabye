"""Build a fixed-size ELECTRA discriminator for the offline NPU experiment."""

import hashlib
from pathlib import Path

import msgpack
import numpy as np
import openvino as ov
from openvino import opset13 as op

work = Path(".build/quality/electra")

BATCH, LENGTH = 8, 48


def tensor(code, data):
    if code != 1:
        raise ValueError("Expected a Flax ndarray")
    shape, dtype, raw = msgpack.unpackb(data)
    if dtype != "float32":
        raise ValueError(dtype)
    return np.frombuffer(raw, dtype="<f4").reshape(shape)


def dense(x, params):
    return op.add(op.matmul(x, params["kernel"], False, False), params["bias"])


def norm(x, params):
    scaled = op.mvn(x, op.constant([-1]), True, 1e-12, "inside_sqrt")
    return op.add(op.multiply(scaled, params["scale"]), params["bias"])


def layer(x, mask, params):
    attn = params["attention"]

    def heads(name):
        y = dense(x, attn["self"][name])
        return op.transpose(op.reshape(y, [BATCH, LENGTH, 4, 64], False), [0, 2, 1, 3])

    qk = op.matmul(heads("query"), heads("key"), False, True)
    scores = op.add(op.multiply(qk, np.float32(0.125)), mask)
    context = op.matmul(op.softmax(scores, -1), heads("value"), False, False)
    context = op.reshape(
        op.transpose(context, [0, 2, 1, 3]), [BATCH, LENGTH, 256], False
    )
    out = attn["output"]
    x = norm(op.add(x, dense(context, out["dense"])), out["LayerNorm"])
    hidden = op.gelu(dense(x, params["intermediate"]["dense"]), "erf")
    out = params["output"]
    return norm(op.add(x, dense(hidden, out["dense"])), out["LayerNorm"])


def graph():
    data = (work / "flax_model.msgpack").read_bytes()
    if (
        hashlib.sha256(data).hexdigest()
        != "732fbc87c683a6d2430ee2060068c2eba2b2ee286dabd8acc5921d192f055970"
    ):
        raise ValueError("Unexpected ELECTRA weights")
    params = msgpack.unpackb(data, ext_hook=tensor)
    encoder = params["electra"]
    emb = encoder["embeddings"]
    ids = op.parameter([BATCH, LENGTH], np.int32, name="ids")
    mask = op.parameter([BATCH, 1, 1, LENGTH], np.float32, name="mask")
    token = op.gather(emb["word_embeddings"]["embedding"], ids, 0)
    positions = emb["position_embeddings"]["embedding"][:LENGTH]
    x = op.add(token, positions + emb["token_type_embeddings"]["embedding"][0])
    x = dense(norm(x, emb["LayerNorm"]), encoder["embeddings_project"])
    for i in range(12):
        x = layer(x, mask, encoder["encoder"]["layer"][str(i)])
    head = params["discriminator_predictions"]
    logits = dense(op.gelu(dense(x, head["dense"]), "erf"), head["dense_prediction"])
    return ov.Model([logits], [ids, mask], "electra-small")


if __name__ == "__main__":
    ov.save_model(graph(), work / "model.xml", compress_to_fp16=True)
    compiled = ov.Core().compile_model(work / "model.xml", "NPU")
    blob = compiled.export_model()
    (work / "model.blob").write_bytes(
        blob if isinstance(blob, bytes) else blob.getvalue()
    )

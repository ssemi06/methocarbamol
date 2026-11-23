"""Run a TensorFlow SavedModel serving graph with its original inference parameters.

The pinned training checkpoints put optimizer state after all trainable tensors.
This loader reads each tensor by its checkpoint key through TensorFlow's BundleReader.
The graph, parameter values and ASKCOS recommendation method are unchanged.
"""

import json

import numpy as np
import tensorflow as tf
from tensorflow.core.protobuf.saved_model_pb2 import SavedModel


class ServingGraph:
    def __init__(self, folder):
        snapshot = SavedModel()
        snapshot.ParseFromString((folder / "saved_model.pb").read_bytes())
        meta = snapshot.meta_graphs[0]
        serving = meta.signature_def["serving_default"]
        self.graph = tf.Graph()
        self.session = tf.compat.v1.Session(
            graph=self.graph,
            config=tf.compat.v1.ConfigProto(
                intra_op_parallelism_threads=2, inter_op_parallelism_threads=2
            ),
        )
        reader = tf.train.load_checkpoint(str(folder / "variables" / "variables"))
        with self.graph.as_default():
            tf.import_graph_def(meta.graph_def, name="")
            self.inputs = {
                k: self.graph.get_tensor_by_name(spec.name)
                for k, spec in serving.inputs.items()
            }
            self.outputs = {
                k: self.graph.get_tensor_by_name(spec.name)
                for k, spec in serving.outputs.items()
            }
            nodes = meta.object_graph_def.nodes
            restored = set()
            for layer in nodes[0].children:
                if not layer.local_name.startswith("layer_with_weights-"):
                    continue
                for child in nodes[layer.node_id].children:
                    variable = nodes[child.node_id]
                    if (
                        not variable.HasField("variable")
                        or not variable.variable.trainable
                    ):
                        continue
                    name = variable.variable.name
                    resource = self.graph.get_tensor_by_name(name + ":0")
                    key = f"{layer.local_name}/{child.local_name}/.ATTRIBUTES/VARIABLE_VALUE"
                    # Use a feed rather than embedding large arrays as GraphDef constants.
                    data = reader.get_tensor(key)
                    value = tf.compat.v1.placeholder(
                        tf.as_dtype(data.dtype), shape=data.shape
                    )
                    assign = tf.raw_ops.AssignVariableOp(resource=resource, value=value)
                    self.session.run(assign, feed_dict={value: data})
                    restored.add(name)
            for output in self.outputs.values():
                required = {
                    tensor.op.name
                    for tensor in output.op.inputs
                    if tensor.dtype == tf.resource
                }
                if not required.issubset(restored):
                    raise ValueError(
                        f"Missing SavedModel inference parameters: {required - restored}"
                    )

    def __call__(self, **kwargs):
        feeds = {self.inputs[key]: np.asarray(value) for key, value in kwargs.items()}
        results = self.session.run(self.outputs, feed_dict=feeds)
        return {key: tf.convert_to_tensor(value) for key, value in results.items()}


def load_recommender(config):
    from app.v2.services import results_preprocess
    from app.v2.services.recommender import ReactionContextRecommenderFP

    model = ReactionContextRecommenderFP(None, config=config)
    with model.reagent_encoder_path.open(encoding="utf-8") as stream:
        model.reagent_encoder = results_preprocess.generate_reagents_encoder2(
            json.load(stream)
        )
    model.reagent_decoder = {v: k for k, v in model.reagent_encoder.items()}
    for name in ("reagent", "temperature", "reagent_quantity", "reactant_quantity"):
        folder = getattr(model, name + "_model_path")
        setattr(model, name + "_model", ServingGraph(folder))
    return model

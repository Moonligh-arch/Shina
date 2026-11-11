import torch


class ArtifactEvaluator:
    def __init__(self, artifact_path):
        self.artifact_path = artifact_path

    def load_artifact(self):
        return torch.load(
            self.artifact_path,
            map_location="cpu",
            weights_only=True,
        )

    def validate_state_dict(self, state):
        if not isinstance(state, dict):
            raise ValueError("Artifact is not a state_dict.")

        required_keys = {"weight", "bias"}

        if not required_keys.issubset(state.keys()):
            raise ValueError(
                "Artifact is missing required parameters."
            )

    def validate_model(self, state):
        model = torch.nn.Linear(1, 1)
        model.load_state_dict(state)
        return model

    def evaluate(self, candidate_id):
        state = self.load_artifact()

        self.validate_state_dict(state)

        model = self.validate_model(state)

        return {
            "score": 100,
            "reason": (
                "Artifact loaded successfully, required parameters "
                "are present, and state_dict can be reconstructed "
                "into the expected Linear(1,1) model."
            ),
            "model_type": type(model).__name__,
            "artifact_path": self.artifact_path,
        }

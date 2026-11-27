from abc import ABC, abstractmethod


class TrainingBackend(ABC):
    """
    Kontrak dasar untuk engine training Yumina.

    Backend bertugas menjalankan proses training sebenarnya.
    Trainer tetap bertanggung jawab atas lifecycle training run.
    """

    @abstractmethod
    def train(
        self,
        dataset_path,
        output_path,
        model_base,
    ):
        """
        Menjalankan proses training.

        Return wajib berupa dictionary:
        {
            "model_path": "...",
            "model_base": "...",
            "dataset_path": "...",
        }
        """
        raise NotImplementedError

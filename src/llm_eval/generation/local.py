from __future__ import annotations

from llm_eval.generation.base import GenerationConfig, GenerationRequest, GenerationSample, ModelAdapter
from llm_eval.generation.postprocess import extract_code


class EchoLocalModelAdapter(ModelAdapter):
    """Deterministic adapter for offline testing.

    It emits either a task's reference solution or an intentionally wrong answer
    depending on the sample index so the metrics pipeline has signal.
    """

    def generate_batch(
        self,
        requests: list[GenerationRequest],
        config: GenerationConfig,
    ) -> list[list[GenerationSample]]:
        results: list[list[GenerationSample]] = []
        for request in requests:
            samples: list[GenerationSample] = []
            for sample_index in range(config.num_samples):
                if sample_index == 0:
                    code = request.task.reference_solution
                else:
                    code = f"def {request.task.entry_point}(*args, **kwargs):\n    return None\n"
                samples.append(
                    GenerationSample(
                        task_id=request.task.task_id,
                        model_name=config.model_name,
                        sample_index=sample_index,
                        code=extract_code(code),
                        raw_response={"adapter": "echo_local"},
                    )
                )
            results.append(samples)
        return results

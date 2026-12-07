import base64
import unittest
from pathlib import Path

from picgen.engines.base import GenerateRequest
from picgen.engines.sdcpp import SDCppEngine

SPEC = {
    "type": "sdcpp",
    "dir": "~/engine/sd.cpp",
    "server_url": "http://127.0.0.1:1234",
    "recipe": "z-image-turbo",
    "models": {
        "diffusion_model": "diffusion_models/model.gguf",
        "llm": "text_encoders/encoder.gguf",
        "vae": "vae/ae.safetensors",
    },
}


class PayloadTests(unittest.TestCase):
    def setUp(self):
        self.engine = SDCppEngine(SPEC)

    def test_text_to_image_payload(self):
        payload = self.engine.build_payload(
            GenerateRequest(prompt="a cat", width=512, height=512)
        )
        self.assertEqual(payload["prompt"], "a cat")
        self.assertEqual(payload["width"], 512)
        self.assertEqual(payload["model"]["recipe"], "z-image-turbo")
        self.assertNotIn("init_image", payload)
        self.assertNotIn("strength", payload)

    def test_image_to_image_payload(self):
        raw = b"fake-png-bytes"
        payload = self.engine.build_payload(
            GenerateRequest(
                prompt="make it snowy",
                width=512,
                height=640,
                init_image=raw,
                strength=0.55,
            )
        )
        self.assertEqual(
            base64.b64decode(payload["init_image"]), raw
        )
        self.assertAlmostEqual(payload["strength"], 0.55)
        self.assertEqual(payload["height"], 640)

    def test_model_ids_are_forwarded(self):
        payload = self.engine.build_payload(GenerateRequest(prompt="x"))
        self.assertEqual(
            payload["model"]["models"]["vae"], "vae/ae.safetensors"
        )

    def test_relative_model_path(self):
        self.assertEqual(
            self.engine.model_path("vae/ae.safetensors"),
            self.engine.models_dir / "vae/ae.safetensors",
        )

    def test_absolute_model_path_is_kept(self):
        self.assertEqual(
            self.engine.model_path("/models/other.safetensors"),
            Path("/models/other.safetensors"),
        )

    def test_port_from_url(self):
        self.assertEqual(self.engine.port(), 1234)


if __name__ == "__main__":
    unittest.main()

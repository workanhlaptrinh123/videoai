"""Protect the shared Raw Editor and Telegram narration defaults."""
import os
from pathlib import Path
import tempfile
import unittest
from unittest.mock import patch

import generate_video
import generate_voice


class DefaultVoiceTest(unittest.TestCase):
    def test_editor_uses_credentials_saved_by_installer(self):
        with tempfile.TemporaryDirectory() as tmp, patch.dict(os.environ, {}, clear=True):
            editor = Path(tmp)
            (editor / ".env").write_text(
                "PBAI_CODEX_API_KEY=installer-test\nPBAI_CODEX_BASE_URL=https://provider.example/v1\n"
                f"PBAI_PRESENTER_RUNTIME={(editor / 'test-runtime').as_posix()}\n", encoding="utf-8"
            )
            with patch.object(generate_video.edit, "HERE", editor):
                self.assertEqual(generate_video.configured_key(), "installer-test")
                self.assertEqual(generate_video.configured_base_url(), "https://provider.example/v1/")
                self.assertEqual(generate_voice.presenter_runtime(), (editor / "test-runtime").resolve())
                with patch.dict(os.environ, {"TOKEN_CODEX_API_KEY": "direct-test"}):
                    self.assertEqual(generate_video.configured_key(), "direct-test")

    def test_default_ignores_an_existing_cloud_key(self):
        with patch.dict(os.environ, {}, clear=True), patch.object(
            generate_voice.tts, "load_env", return_value={"GIONGAI_API_KEY": "unused"}
        ):
            self.assertEqual(generate_voice.cloud_config(), {})
        voice, portrait = generate_video.presenter_direction(
            "Video về học lập trình", "An adult woman.", has_photo=False
        )
        self.assertEqual(voice, "male")
        self.assertIn("adult man as the presenter", portrait)
        self.assertEqual(generate_voice.VOICES[voice][1:], (2, 1.2))

    def test_explicit_voice_and_photo(self):
        self.assertEqual(generate_video.presenter_direction(
            "Giọng nữ", "Ảnh có sẵn", has_photo=True
        ), ("female", "Ảnh có sẵn"))
        self.assertEqual(generate_video.presenter_preferences("MC nữ, giọng nam"), ("male", "female"))

    def test_cloud_provider_requires_opt_in(self):
        with patch.dict(os.environ, {}, clear=True), patch.object(
            generate_voice.tts, "load_env", return_value={
                "PBAI_TTS_PROVIDER": "giongai", "GIONGAI_API_KEY": "configured",
            }
        ):
            self.assertEqual(generate_voice.cloud_config()["GIONGAI_API_KEY"], "configured")

    def test_missing_male_model_is_installed_once(self):
        with tempfile.TemporaryDirectory() as tmp:
            runtime = Path(tmp)
            model = runtime / generate_voice.MALE_MODEL

            def install(directory):
                self.assertEqual(directory, runtime)
                model.touch()
                model.with_suffix(".onnx.json").touch()

            with patch.object(generate_voice, "install_male_model", side_effect=install) as fetch:
                self.assertEqual(generate_voice.require_model(runtime, "male"), model)
                self.assertEqual(generate_voice.require_model(runtime, "male"), model)
                fetch.assert_called_once_with(runtime)


if __name__ == "__main__":
    unittest.main()

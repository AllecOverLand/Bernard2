# Bernard 2

Bernard is a Python desktop assistant prototype. It takes a spoken request, decides which tool to use and can draw on earlier conversations when answering. It also experiments with camera input, local inference and code generation.

## Follow a request through the code

| Question | Where to look |
| --- | --- |
| How does the assistant handle a request? | [Main loop](main.py) and [intent routing](intent_router.py) |
| How does it find past conversations? | [Memory manager](memory_manager.py) and [grounded recall](grounded_recall.py) |
| How are events recorded? | [Database helpers](core/database_manager.py) and [database viewer](database_viewer.py) |
| How does it handle camera input? | [Camera service](camera_service.py) and [vision module](senses/vision/vision_module.py) |

The [design notes](mod_plan/) describe work in progress. Some modules are standalone experiments. Start with `main.py` to see which paths are wired into the application.

## Local setup

Use a disposable development environment. Review `command_handle` and [the coding agent](py_writer.py) before launching. The assistant can start programs, run generated code and write files. Keep sensitive folders and accounts outside the test environment.

From the project root in Windows PowerShell, start with the following commands.

```powershell
python -m venv .venv
.\.venv\Scripts\Activate.ps1
python -m pip install -r requirements.txt
python -m pip install SpeechRecognition
python -m spacy download en_core_web_sm
```

The dependency list is a development snapshot. Native audio, vision and machine learning packages may require compatible wheels or build tools. Model weights and local databases are excluded.

Create a local `config.env` in the project root. The entry point reads `OpenAiKey` and passes it to the OpenAI client. You can also supply `OPENAI_API_KEY` through the environment.

```dotenv
OpenAiKey=replace_with_your_own_key
```

Run `python main.py` from the same directory. For a first test, ask a short question without personal details. Check the console for the selected intent and response before testing actions.

## Integration notes

- **Audio** — Check microphone access and playback devices. For Polly, configure AWS credentials outside the repository. Some audio operations also require FFmpeg.
- **Vision** — The vision module expects a local llama.cpp server on port 8080. Check the installation path and model settings before starting it.
- **Privacy** — Provider calls may transmit prompts and incur charges. Keep recordings, camera data, cookies, credentials and conversation databases local. Use synthetic inputs when debugging.
- **Troubleshooting** — If startup fails before a request, check the working directory, the spaCy model and the Python environment first. Historical provider integrations may need updates.

## License

This project is licensed under the MIT License. Please credit the original author when reusing this project.

# Prompt skills

A skill is a small JSON file. PicGen shows each file in the **Prompt skill**
dropdown. **Apply skill** turns it on/off; when it is off your prompt is sent
exactly as typed.

## Format

```json
{
  "id": "realistic",
  "name": "Realistic",
  "description": "Shown as a tooltip",
  "suffix": "photorealistic, natural lighting, fine detail",
  "negative": "cartoon, painting, plastic skin"
}
```

- `id` must be unique (defaults to the file name).
- `suffix` is appended to the positive prompt.
- `negative` is appended to the negative prompt.
- All fields except `id` are optional.

## Add your own

1. Drop a new file in this folder (or `~/.config/picgen/skills/`).
2. Restart PicGen, or press `Ctrl/Cmd+R`? No — just reopen the app for now.

You do not need to edit any Python code.

## Why not an LLM?

The web UI's "Enhance" feature calls a chat-completions API, which needs a
key/network. PicGen is offline by design, so skills are deterministic
templates. That also means they cannot make a prompt smarter — only add
style/quality wording. If a skill hurts a result, switch it off.

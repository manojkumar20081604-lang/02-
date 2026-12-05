# Assets

Place your assistant avatar image here as `avatar.png`.

The state manager renders this image on both surfaces (desktop and notch)
and applies a state-specific coloured glow around it:

- `idle`        → green glow
- `listening`   → pink glow, pulsing
- `thinking`    → amber glow, spinning
- `speaking`    → purple glow, breathing
- `working`     → blue glow
- `interrupted` → red glow, alert pulse

To use your Zero Two reference image, copy it into this directory:

```
cp /path/to/ZeroTwo.png tauri-assistant/ui/assets/avatar.png
```

If no `avatar.png` is present, the avatar will render as a transparent
placeholder with the state glow still applied.

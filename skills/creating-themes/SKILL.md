---
name: creating-themes
description: "Builds Claude Desktop themes, mods that call $.theme.set with colors, a backdrop scene, message style and sound. Use when making a theme, or when a theme loads but draws nothing."
---

# Creating Claude Themes

**Author: z0rd0n88.** A theme is a mod (see `creating-mods`) whose job is to
call `$.theme.set` once per session. Working themes to copy:
`claude-mod-ity/themes/y2chaos` and `claude-mod-ity/themes/erowid`.

**Do not guess names or ranges.** Load the built-in `plugin-authoring` skill
first. It names its `look.md` (the long form of everything below) and
`examples/look.ts` for the running build. This skill adds the traps hit on
real themes.

Only the Desktop and mobile apps draw a theme. The terminal and editors draw
none: `isDrawn: false` with a `reason` says so. On the terminal, color goes
in what a `ui.render` hook draws, such as a `StatusLine`.

Version floors from the official mods docs: a backdrop `scene` needs Claude
Code v2.1.323 or later, and `style` needs v2.1.329 or later in the Code tab.

## Shape of a theme mod

```
themes/<name>/
  .claude-plugin/plugin.json      name, version, description, author
  hooks/hooks.json                { "modules": ["./register.tsx"] }
  hooks/register.tsx              session.start calls $.theme.set; Backdrop hook if there is a scene
  hooks/make-colors.js + .d.ts    copied unchanged from plugin-authoring
  tests/theme.test.ts             stubs theme.set, checks the call and the scene size
  .gitignore                      .claude-plugin/types/ and tsconfig.json
```

## A theme, whole

The skeleton of `themes/y2chaos/hooks/register.tsx`. The official docs show
the same two hooks: set the backdrop at `session.start`, then draw it from a
`Backdrop` hook that skips every other mod's scene.

```tsx
import type { Register, ThemeSetArgs } from 'claude-code'
import { makeColors } from './make-colors.js'

const SCENE = 'my-theme-scene'
const { theme } = makeColors({ label: 'My theme', roles: { accent: '#83A598', danger: '#FB4934', success: '#B8BB26', warning: '#FE8019', pro: '#D3869B' }, dark: { gray: { anchors: { 'surface-0': '#030504', 'text-primary': '#E3F6EA' } } } })

const PLAIN: ThemeSetArgs = { colors: theme, backdrop: { scene: SCENE, glass: { blur: 0, opacity: 0.6 } } }

export const register: Register = on => {
  on('session.start', async ($, e, next) => {
    try {
      await $.theme.set({ ...PLAIN, style: { Text: { fontSize: 17, lineHeight: 27 } } })
    } catch {
      await $.theme.set(PLAIN) // a build without `style` refuses the whole call
    }
    return next(e)
  })

  on('ui.render', { component: 'Backdrop' }, ($, e, next) => {
    if ((e.surface !== 'desktop' && e.surface !== 'mobile') || e.props.plugin !== $.plugin.name || e.props.scene !== SCENE) return next(e)
    const { Svg } = $.ui.resolve(e)
    return <Svg source={BACKDROP_SVG} alt="Describe the scene" />
  })
}
```

## Workflow

1. **Colors.** Never write the roughly 100 design-system names by hand: a
   wrong name paints nothing and says nothing. Copy `make-colors.js` and
   `make-colors.d.ts` from the `plugin-authoring` folder into `hooks/`,
   unchanged, and call `makeColors({ label, roles, light, dark })`. Copy them
   again when the build updates.
2. **Anchors.** Per mode: `surface-0` (darkest) and `text-primary` are
   required. `surface-1` to `surface-3`, `text-secondary` and `text-muted`
   are optional. Roles: `accent`, `danger`, `success`, `warning`, `pro`.
   Every color is a six-digit hex.
3. **Read `problems`.** Work until no line starts `Desktop won't paint this
   theme`, because Desktop then ignores the whole theme. The usual cause is a
   dark-mode `surface-3` too light for `text-muted`. The other lines still
   paint.
4. **Set it in `session.start`**, in one call, every time: a reload or
   `--resume` drops the theme. `$.theme.set` replaces the whole theme, so
   send colors, backdrop, style and sound together.
5. **Fall back.** An older build throws on `style` or `sound` and sets
   nothing. Catch it and set the theme again without them, as above. Show
   `set.reason` with `$.ui.status` when `isDrawn` is false.
6. **Backdrop scene.** `backdrop: { scene, glass }` needs a `ui.render` hook
   on `Backdrop` that returns an `Svg`. Check `e.props.plugin` and
   `e.props.scene`, and `return next(e)` for anyone else's scene.
7. **Test and check.** `claude plugin validate` does not look inside a theme.
   Run `claude plugin test`, then `tsc -p <theme>`. Annotate a theme held in
   a constant as `ThemeSetArgs`, or it widens to `string`. `checkColors(colors)`
   from `make-colors.js` names wrong keys.
8. **Ask the person to look**, in both modes, with a long code block and at a
   larger text size. Tests paint nothing and play no sound.

## What fails with no error

- A `colors` key that is not a design-system name or one of the four message
  colors, such as `background`, or `surface-0` written straight into `inputs`.
- A `backdrop` scene with no `Backdrop` hook.
- A scene the engine refuses (an `Svg` holding `<image>`): `isDrawn` still
  says true, and only the debug log says why.
- **A scene over the size limit.** Desktop writes the markup out again and
  leaves the scene blank past 131,072 characters. The rewrite expands tags
  and CSS, so keep scenes of many short tags under about 55,000 and plain
  long paths under about 110,000. Measure **bytes**, not characters:
  y2chaos 0.8.3 drew at 129,637 bytes and 0.9.0 at 132,027 did not, because
  its non-ASCII glyphs are 3 bytes each. Its test pins the last size known
  to draw.
- Scene structure: more than 128 tag levels, 512 `fe` tags, or 256 patterns,
  masks, clip paths and markers together.

## Design rules worth keeping

- Tint the grays from the theme's hue, with neighbors a few percent apart.
- `text-primary` at 7:1 or better on every surface, `text-muted` at 4.5:1 on
  `surface-0` and `surface-2`. Passing `problems` is a floor.
- `danger` stays red, `success` green, `warning` amber.
- Both modes, unless the idea cannot work in one (`overrideColorScheme:
  'dark'` forces one, as y2chaos does).
- Over a backdrop, any color can lie behind a row. Give message and tool rows
  a solid or nearly solid `backgroundColor`, or the contrast rule draws them
  in the app's own colors.
- Take the spirit of an era or place, never a company's logo, artwork or font.
- Keep scene motion slow: flashing more than 3 times a second freezes it.
  Give moving parts a resting state for reduced-motion users.

## style (Desktop conversation rows)

Parts: `Text`, `Heading`, `UserMessage`, `AssistantMessage`, `ToolUse`.
Lengths are plain numbers. `lineHeight` is in points (24, never 1.5) and at
least `fontSize`. `fontSize` runs 11 to 28. `fontFamily` is a list of one
generic (`sans`, `serif`, `mono`, `code`, `cursive`). `rotate` runs -3 to 3.
Color names like `surface-1` follow the mode, and raw hex does not.
Permission prompts, questions, code blocks and the message box keep the
app's look, and the person's accessibility settings win.

## sound

`sound: { ambience?, cues? }` is numbers, never a file. Keep it quiet and
sparse. An out-of-range value throws and sets nothing, and older builds throw
too, so catch it and retry without `sound`.

Evaluation scenarios for this skill: [evals/evals.json](evals/evals.json).

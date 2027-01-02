# Parent Android source assets

`icon.png` (1024x1024) and `splash.png` (2732x2732) are generated from the
EduLink mark in `public/icons/edulink.svg`. They are the source inputs for
Capacitor's Android asset generator. The Parent workspace pins
`@capacitor/assets` 4.0.0 and exposes a root script. After `npm install`, run
this from the repository root:

```bash
npm run assets:parent:android
```

See the [official Capacitor Assets guide](https://github.com/ionic-team/capacitor-assets)
for source layout and platform options.
The generator output belongs to the generated Android project and should not
be edited by hand. Re-run the command whenever the approved source icon changes.
The artwork is an initial EduLink brand direction; obtain owner brand approval
before publishing APKs to schools.

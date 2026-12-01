<a href="https://londo.me">
<picture>
  <source media="(prefers-color-scheme: dark)" srcset="assets/header-night.svg">
  <img src="assets/header-day.svg" width="100%" alt="Londopy: a park-map view of Mt. Baldy (Mount San Antonio) in shaded relief, seen from the south with snow on top, with the surrounding peaks named, the trailhead and chairlift marked, and five real routes to the summit, one per domain (climbing, medicine, systems, security, devtools), two projects on each">
</picture>
</a>
<sub>Trails: USDA Forest Service, via <a href="https://github.com/Londopy/baldy-closure-routes">baldy-closure-routes</a>. Terrain: 3DEP data courtesy of the U.S. Geological Survey.</sub>

I'm London, an engineering student. I write software for climbing, emergency medicine, Windows, security and amateur radio, mostly in Rust and Python.

I'm a Wilderness First Responder and SPRAT Level 1 rope access tech, and a lot of these projects come from that. ropesim gets checked against real fall factors, and drugdose started as the dosing protocol I was already carrying on paper.

Everything is listed with writeups at [londo.me](https://londo.me). I write about security, systems and radio on [the blog](https://londo.me/blog/).

<picture>
  <source media="(prefers-color-scheme: dark)" srcset="assets/stats-night.svg">
  <img src="assets/stats-day.svg" width="100%" alt="A neofetch-style card: Mt. Baldy drawn in ASCII from the south, beside my GitHub numbers (public repos, stars, pull requests merged upstream, commits in the last year, latest release) and a language bar">
</picture>

## Projects

- **[nexium](https://github.com/Londopy/nexium)**: my own programming language. It compiles to native code through C, uses reference counting instead of a tracing GC, and has a checked effect system that says whether a function can allocate, block or panic. One source tree can ship as a C library, a Python wheel, a Rust crate or a CLI.
- **[capture-bypass](https://github.com/Londopy/capture-bypass)**: clears `WDA_EXCLUDEFROMCAPTURE` by DLL injection, so windows that opted out of screen capture show up again. Rust, egui.
- **[ropesim](https://github.com/Londopy/ropesim)**: lead-fall simulator to UIAA 101 / EN 892. A damped-spring RK4 model in Rust, used from Python through PyO3, with a CLI and a desktop app. `pip install ropesim`
- **[deadpoint](https://github.com/Londopy/deadpoint)**: finds weak random number generators, then proves it by recovering MT19937, LCG or xorshift state with Z3 and predicting the next outputs. `pip install deadpoint`
- **[otinv](https://github.com/Londopy/otinv)**: reads Zeek logs from a small water or power utility's control network and writes an asset inventory and a list of what to fix first. It never sends a packet to the network it describes.
- **[DiresQ](https://github.com/Skythe7/DiresQ)**: a disaster-response app that tracks the volunteers going in, so someone notices when a person misses a check-in. Built with [@Skythe7](https://github.com/Skythe7) at Katy Youth Hacks 2026; it placed third in the Software Development track at Reverie Hacks 2026. [The story](https://londo.me/blog/posts/diresq/).

Also: [patchnotes](https://github.com/Londopy/patchnotes) and [timefuzz](https://github.com/Londopy/timefuzz) on PyPI, [nxtls](https://github.com/Londopy/nxtls) (TLS 1.3 in nexium, not reviewed yet), [whumpf](https://github.com/Londopy/whumpf) (avalanche bulletins on 3D terrain), [drugdose](https://github.com/Londopy/drugdose), [HideDesktopApps](https://github.com/Londopy/HideDesktopApps), [EraSwitch](https://github.com/Londopy/EraSwitch), and some amateur radio tools: [wsprpool](https://github.com/Londopy/wsprpool), and [hamzip](https://github.com/Londopy/hamzip), [netcast](https://github.com/Londopy/netcast) and [ofm](https://github.com/Londopy/ofm), which haven't been on the air yet.

## Recently released

<!--START_SECTION:releases-->
- [ridgewarden-radar](https://github.com/Londopy/ridgewarden-radar) [`v0.2.0`](https://github.com/Londopy/ridgewarden-radar/releases/tag/v0.2.0), 7 days ago
- [ridgewarden](https://github.com/Londopy/ridgewarden) [`v0.2.0`](https://github.com/Londopy/ridgewarden/releases/tag/v0.2.0), 7 days ago
- [sitemon](https://github.com/Londopy/sitemon) [`v0.5.1`](https://github.com/Londopy/sitemon/releases/tag/v0.5.1), 7 days ago
- [undervoice](https://github.com/Londopy/undervoice) [`v0.6.0`](https://github.com/Londopy/undervoice/releases/tag/v0.6.0), 7 days ago
- [wsprpool](https://github.com/Londopy/wsprpool) [`v0.3.0`](https://github.com/Londopy/wsprpool/releases/tag/v0.3.0), 7 days ago
- [b2trace](https://github.com/Londopy/b2trace) [`v0.4.0`](https://github.com/Londopy/b2trace/releases/tag/v0.4.0), 7 days ago
<!--END_SECTION:releases-->

## Contact

Discord `_londo.`, or `/msg Londopy` on [Libera.Chat](https://web.libera.chat) (I stay connected, so it reaches me when I'm away). There's also a [contact form](https://londo.me/contact/) on the site.

<picture>
  <source media="(prefers-color-scheme: dark)" srcset="assets/register-night.svg">
  <img src="assets/register-day.svg" width="100%" alt="A summit register for Mt. San Antonio, signed Londopy on each line, listing my latest commits, releases and pull requests merged upstream">
</picture>

<picture>
  <source media="(prefers-color-scheme: dark)" srcset="assets/bighorn-night.svg">
  <img src="assets/bighorn-day.svg" width="100%" alt="My contribution graph for the last year, with a pixel bighorn sheep hopping across the busy days and grazing them down">
</picture>

<img src="profile-3d-contrib/profile-season-animate.svg" width="100%" alt="My contributions as a 3D sculpture, one column per day, coloured by season">
<sub>The 3D sculpture is rebuilt nightly by <a href="https://github.com/yoshi389111/github-profile-3d-contrib">github-profile-3d-contrib</a>.</sub>

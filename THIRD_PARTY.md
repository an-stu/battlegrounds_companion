# Third-party notices

This is an independent implementation inspired by
[HearthSim/HSTracker](https://github.com/HearthSim/HSTracker), which is
distributed under the MIT License. Release builds include HSTracker's
`HearthMirror.framework` for read-only discovery of the five Battlegrounds
minion types in the current game. The golden-minion compositor also bundles
HSTracker's premium border, stats, taunt, reborn, deathrattle, divine-shield,
poisonous, and venomous PNG overlays. No BobsBuddy binary is included.

The bundled card-pool index is mechanically derived from the public
[`HearthSim/hsdata`](https://github.com/HearthSim/hsdata) `CardDefs.xml`
snapshot identified in `data/source.json`, plus the public HSReplay
Battlegrounds tag-overrides endpoint for live card-pool hotfixes.

Release builds bundle the current solo-pool card tiles and Battlegrounds card
renders from `art.hearthstonejson.com`; missing images after a game update are
cached on first use. HearthstoneJSON asks clients to cache or re-host images
instead of treating it as a high-traffic CDN.

Hearthstone and all card names, text, and game data are copyright Blizzard
Entertainment. This project is unofficial and is not affiliated with or
endorsed by Blizzard Entertainment, HearthSim, HSTracker, or HSReplay.net.

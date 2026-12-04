# Changelog

## [0.2.2](https://github.com/et1kette/wripli-ha/compare/v0.2.1...v0.2.2) (2026-12-04)


### 🐛 Fixed

* fail the update when the portal cannot reach the device ([#15](https://github.com/et1kette/wripli-ha/issues/15)) ([e36f664](https://github.com/et1kette/wripli-ha/commit/e36f6649d5b900bba0e5f762b7f2a92dd7cc5496))
* hold water used today back until the device's meter backs it up ([#14](https://github.com/et1kette/wripli-ha/issues/14)) ([8c18e74](https://github.com/et1kette/wripli-ha/commit/8c18e7418c00a92b09c8dc9c0e085e83aefc28a2))
* never believe a capacity of 0 relayed while the device is out of reach ([#16](https://github.com/et1kette/wripli-ha/issues/16)) ([ab7b463](https://github.com/et1kette/wripli-ha/commit/ab7b46395b8501a0415b989e9f0b5c93fafb623f))

## [0.2.1](https://github.com/et1kette/wripli-ha/compare/v0.2.0...v0.2.1) (2026-12-01)


### 🐛 Fixed

* read water used today from the hourly usage table ([#7](https://github.com/et1kette/wripli-ha/issues/7)) ([a2d34fa](https://github.com/et1kette/wripli-ha/commit/a2d34fa7134853d0e8c4c469538fbe2a205bc19c))
* take current flow and capacity from the portal's live connection ([#8](https://github.com/et1kette/wripli-ha/issues/8)) ([5ed24ac](https://github.com/et1kette/wripli-ha/commit/5ed24ac4421528eb941688a5d9b67065e8462830))

## [0.2.0](https://github.com/et1kette/wripli-ha/compare/v0.1.0...v0.2.0) (2026-11-29)


### ⚠ BREAKING CHANGES

* setup asks for the Wripli email instead of a username; the demo entities and the options flow are gone.

### 🎉 What's new

* add a Wripli brand icon ([#4](https://github.com/et1kette/wripli-ha/issues/4)) ([5c5d395](https://github.com/et1kette/wripli-ha/commit/5c5d395a38180320ae8969cd3d329947168d5ec2))
* initialise the Wripli integration ([#1](https://github.com/et1kette/wripli-ha/issues/1)) ([1946a73](https://github.com/et1kette/wripli-ha/commit/1946a73cfac709a6f3d5b03e7b4584da57bef2a0))
* read Wripli systems from the wripli.com portal ([#2](https://github.com/et1kette/wripli-ha/issues/2)) ([278d871](https://github.com/et1kette/wripli-ha/commit/278d87101a644104dacbdcf980a17e49bbedb169))

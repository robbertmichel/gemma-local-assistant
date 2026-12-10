#!/bin/zsh
app="${0:A:h}/dist/Voice Assistant.app"
[[ -d "$app" ]] || app="${0:A:h}/Voice Assistant.app"
open -a "$app"

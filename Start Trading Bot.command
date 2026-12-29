#!/bin/bash
# Double-click this on a Mac to start the demo bot with its screen. Pretend money only.
cd "$(dirname "$0")" || exit 1
python3 -m demo.trader screen
echo
read -r -p "The bot has ended. Press Return to finish. "

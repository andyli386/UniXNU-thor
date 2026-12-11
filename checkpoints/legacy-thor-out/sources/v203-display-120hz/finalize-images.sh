#!/bin/bash
set -euo pipefail
cd "$(dirname "$0")"
export PATH=/opt/homebrew/bin:/usr/bin:/bin:/usr/sbin:/sbin
py=/opt/homebrew/bin/python3.13
"$py" -I package-v203.py package C > package-C.log
"$py" -I package-v203.py verify C > verify-C.log
"$py" -I package-v203.py package B > package-B.log
"$py" -I package-v203.py verify B > verify-B.log
"$py" -I verify-pair.py > verified-pair.json

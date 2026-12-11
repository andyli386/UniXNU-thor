#!/bin/bash
# Host harness of the modem's serve code (drivers/PongPower/ThorMssServe.inc): kernel types and transports are
# stubbed, the outgoing GLINK send is captured, the EFS partitions are RAM patterns.  The first seven groups are the
# v237 intake's; the eighth (v264) is the kept modem: the request to go online byte for byte, when the mode, the SIM
# and the network are asked, what answers make the modem online, BYE and DEL_SERVER, HELLO answered four times, and (v267) the
# asks repeated until the modem is online and the refusals logged in hexadecimal.
# usage: run.sh [<device repository>]      (default: three levels up; the sources are copied from there at every run)
set -uo pipefail
here=$(cd "$(dirname "$0")" && pwd)
repo=${1:-$(cd "$here/../../.." && pwd)}
inc=$repo/drivers/PongPower
tmp=$(mktemp -d); trap 'rm -rf "$tmp"' EXIT
cp "$here"/{mock.h,test.cc,QcomUimStatusStub.h} "$tmp"/ || exit 2
cp "$inc"/{ThorMssServe.inc,QcomGlink.h,QcomScm.h,QcomSmem.h,ThorPdLocator.h,ThorQrtrProbe.h,ThorSsctlFields.h,ThorUimStatus.h,ThorBasebandState.h} "$tmp"/ || exit 2
clang++ -std=c++17 -stdlib=libc++ -g -O1 -fsanitize=address,undefined -Wno-everything -I"$tmp" "$tmp"/test.cc -o "$tmp"/t 2>"$tmp"/cc.log
rc=$?
if [ $rc -ne 0 ]; then grep -E "error" "$tmp"/cc.log | head -30; exit 2; fi
"$tmp"/t

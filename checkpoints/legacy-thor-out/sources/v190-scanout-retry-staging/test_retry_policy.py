#!/usr/bin/env python3
NOT_READY=0xe00002d8

def connect(results):
    for attempt,status in enumerate(results[:100]):
        if status==0: return True,attempt+1
        if status!=NOT_READY: return False,attempt+1
    return False,min(len(results),100)
assert connect([NOT_READY,NOT_READY,0])==(True,3)
assert connect([0xe00002d9])==(False,1)
assert connect([NOT_READY]*100)==(False,100)
print('PASS: retries only bounded not-ready handoff results; other errors fail immediately')

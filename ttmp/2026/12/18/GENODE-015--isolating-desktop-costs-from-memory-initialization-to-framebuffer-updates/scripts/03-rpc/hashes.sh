#!/bin/bash
set -euo pipefail
cd /dev/shm/genode15-rpc
for k in hw sel4 hw-fault sel4-fault sel4-clock; do
    for app in rpc15_client rpc15_server; do
        objcopy -O binary --only-section=.text "$k/bin/$app" "$k/$app.text"
        cmp "hw/$app.text" "$k/$app.text"
    done
    cmp hw/var/run/rpc15.config "$k/var/run/rpc15.config"
    sha256sum "$k"/{rpc15_client.text,rpc15_server.text,var/run/rpc15.config,var/run/rpc15.img}
done
sha256sum sel4*/var/run/rpc15/boot/sel4

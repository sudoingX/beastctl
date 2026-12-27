# Boot setup (optional)

`./install.sh --boot` adds a root unit that runs `scripts/beast-boot.sh` once per boot:

1. fan profile to `balanced`, because Windows can leave it somewhere else
2. keyboard backlight to max
3. keyboard, eye and base to one color, red unless you change it
4. the lid ripple, only if the control room is not installed

With the control room installed, it brings back whatever you last had on.

Change the color:

```bash
sudo systemctl edit beastctl-boot.service
# [Service]
# Environment=BEAST_COLOR=1EA7FF
```

Logs: `/var/log/beastctl-boot.log`. Remove it with `./install.sh --remove`.

Do not trigger the unit from udev when the lid controller appears. That raced the
kernel's `hid-asus` probe and left the Fn keys unregistered at the login screen.

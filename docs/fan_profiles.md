# Fan Profiles on ROG SCAR 18 G835LX

> The hwmon numbers change between laptops and boots. Look them up first:
>
> ```bash
> CURVES=$(dirname "$(grep -l asus_custom_fan_curve /sys/class/hwmon/hwmon*/name)")
> FANS=$(dirname "$(grep -lx asus /sys/class/hwmon/hwmon*/name)")
> ```

The ASUS EC exposes three thermal profiles, equivalent to Armoury Crate's
Silent / Performance / Turbo. The Linux kernel maps these to a single sysfs
file, and beastctl wraps the writes in shell aliases.

## The three modes

| mode          | EC behavior                                    | when to use                                  |
|---------------|------------------------------------------------|----------------------------------------------|
| `quiet`       | zero-RPM idle, lazy ramp. CPU throttles under sustained load. | silent reading, battery saving, idle        |
| `balanced`    | fans run at low RPM even at idle, ramp earlier | daily driver. recommended default.           |
| `performance` | aggressive ramp, highest power limits          | benchmarks, inference, long builds, recording |

`balanced` is the beastctl default. The boot service (see
[boot_service.md](boot_service.md)) forces this on every boot.

## Shell aliases (via beastctl.aliases.sh)

| command             | action                              |
|---------------------|-------------------------------------|
| `mode`              | print current profile               |
| `mode-quiet`        | switch to quiet                     |
| `mode-balanced`     | switch to balanced                  |
| `mode-performance`  | switch to performance               |

All write commands need `sudo` since the sysfs node is root-writable only.

## Underlying sysfs

The aliases wrap:

```
echo <profile> | sudo tee /sys/firmware/acpi/platform_profile
cat /sys/firmware/acpi/platform_profile            # read current
cat /sys/firmware/acpi/platform_profile_choices    # list valid values
```

This is the same sysfs interface `asusctl` wraps. No extra tool needed.

## Per-profile fan curves

Each profile has a custom 8-point fan curve embedded in the EC. Linux
exposes it via a separate hwmon node:

```
$CURVES/pwm1_auto_point1_temp   # CPU fan, point 1 temp
$CURVES/pwm1_auto_point1_pwm    # CPU fan, point 1 PWM (0-255)
$CURVES/pwm2_auto_point*_*      # GPU fan
$CURVES/pwm3_auto_point*_*      # mid fan
```

Read all 24 points with:

```bash
for f in $CURVES/pwm*_auto_point*_*; do
    printf "%-50s = %s\n" "$f" "$(cat $f)"
done
```

Curves auto-switch when you change `platform_profile`. They're persistent
in EC flash across reboots (Windows and Linux share the same stored
curves, so Armoury Crate edits carry over to Linux and vice-versa).

## Reading live fan + temperature state

Three fan channels, exposed by `asus` hwmon driver:

```bash
cat $FANS/fan1_input    # CPU fan RPM
cat $FANS/fan2_input    # GPU fan RPM
cat $FANS/fan3_input    # mid fan RPM (runs fastest on this SKU)
```

Or simpler via `sensors`:

```bash
sensors                   # full dump: all fans, cores, NVMe, WiFi, package
sensors asus-isa-0000     # just the fans
sensors coretemp-isa-0000 # just CPU cores + package
```

## Behavior under load

Empirically measured on this machine with all 24 cores pegged at 100% for
~20 seconds:

| profile       | cpu_fan      | gpu_fan      | mid_fan      | package temp ceiling |
|---------------|--------------|--------------|--------------|----------------------|
| `quiet`       | stays at 0 until high temp, then slow ramp | same     | same | ~100°C, clocks throttle hard  |
| `balanced`    | ramps from ~2200 rpm idle to ~4500 rpm  | ramps to ~4300 rpm | ramps to ~5000 rpm | ~95°C, mild throttle     |
| `performance` | ramps from ~2400 rpm idle to ~5500 rpm  | ramps to ~5000 rpm | ramps to ~5500 rpm | ~95°C, minimal throttle  |

HX-class chips are designed to run at ~100°C under all-core load with
silicon-enforced clock throttling. That's normal, not a fault. What
`performance` buys you is not lower temps but *less clock throttling*
(more actual work done at the temperature ceiling).

## Related

- [boot_service.md](boot_service.md): systemd unit that forces
  `balanced` on boot.
- [../beastctl.aliases.sh](../beastctl.aliases.sh): the shell aliases source.

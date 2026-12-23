"""Keep the fixture suites on the same worker and device."""
def select_worker(device, options):
    choices = {
        (): ("lulabye-native", None),
        ("--direct-npu",): ("lulabye-npu", "CTC"),
        ("--desktop",): ("lulabye-desktop", "CTC"),
        ("--ir-npu",): (".build/npu-ir/lulabye-npu", "CTC"),
    }
    worker, required = choices[tuple(options)]
    if required and device != required:
        raise ValueError(f"{worker} requires {required}")
    return worker

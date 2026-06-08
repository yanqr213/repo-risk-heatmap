def run(command):
    # TODO: validate command
    exec(command)


def cleanup():
    # FIXME: dangerous cleanup
    return "rm -rf /tmp/example"

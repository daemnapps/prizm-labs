# brand-bridge

How Prizm connects to a brand's own repository: live, straight into the brand's folder. Saving back goes through that repo's own save, and nothing there can be deleted, moved or rewritten from Prizm.

You say "connect <brand>" or "save this to <brand>". Claude runs it. You never type a command.

| | |
|---|---|
| **Read and write** | `brands/<brand>` in Prizm is a link into the brand's real folder: live files, no copies |
| **Save** | `save` commits only the files you name, through the brand repo's own save command |
| **Delete, move, rewrite** | Refused by the machine's guard (a check before every command that resolves every path, links included). Not done by this tool |

    python3 components/brand-bridge/bridge.py connect <brand> --repo <path> --save "<save command with {msg} and {files}>"
    python3 components/brand-bridge/bridge.py status <brand>
    python3 components/brand-bridge/bridge.py save <brand> -m "<what changed>" <file> [<file> ...]

Bridges live outside this repo, in `~/.prizm/bridges/<brand>.json`, because they name repos and paths.

## Keys this tool needs

None.

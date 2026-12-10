# Kitchen Printing

## Default mock operation

Settings starts in `mock` mode. Every successful worker render creates `/data/tickets/job-ID.png` and a UTF-8 `.txt` equivalent. Authenticated staff can view the PNG from Orders; the directory is not published anonymously. Raster output requires the configured Noto CJK font; it deliberately fails instead of silently substituting unreadable Chinese glyphs. The backend image installs the font. Local developers can set `FONT_PATH` to another CJK font.

Version 1.1 tickets show 可可·南洋咖啡店, without the old Chinese/English shop headings. Table numbers, item quantities/names, and selected options use large 48-pixel text in raster mode, with long lines wrapped to the configured paper width. Text mode uses double-width, double-height printing for these lines. Each ticket has a unique print-job number, batch reference, local date/time, NEW / ADD-ON / REPRINT marker, portions, drink temperature, beer package/bottle count, and optional notes. Reprints retain REPRINT / 重印.

A single order submission queues one ticket per nonempty prep group (备菜组). The tickets share the same table, order number and submission time. Each item appears on one ticket.

| Prep group | Menu items |
| --- | --- |
| 云吞面 | Wantan mee |
| 面粉糕 | Mee hoon kueh (面粉粿 on the menu) |
| 饭类 | Rice dishes and the 卤肉 / 咖喱鸡 sides prepared at the rice station |
| 小吃 | Snacks such as nuggets, fried wantan and fries |
| 饮料 | Drinks, water and beer |

With one printer, all tickets go to the main printer. In independent-printer mode, 云吞面, 面粉糕 and 小吃 go to 面档, 饭类 goes to 饭档, and 饮料 goes to 饮料档. A blank rice IP uses the 面档 destination. Settings can print one test ticket for each group.

Customer receipts have an independent printer configuration: Windows USB RAW queue, network printer or mock. Payment and its original receipt job are committed together; refreshing the receipt page never sends another original job. See [customer receipt setup and safety](receipts.md) and [moving to another Windows PC](windows-pc-move.md).

Mock simulations:

| Simulation | Result | Meaning |
| --- | --- | --- |
| success | SENT | Preview rendered; simulated send completed |
| connection_failure | FAILED | No bytes sent; order remains saved |
| timeout | UNKNOWN | Simulated timeout after delivery could have started |
| uncertain | UNKNOWN | Delivery cannot be established |

Change simulation back to success, then use the administrator's reprint action to recover. A new job preserves the original failure and records the actor. It always includes **REPRINT / 重印**, including safe retries, to help the kitchen identify duplicates.

## Queue and delivery safety

Submission and outbox insertion share one transaction. The worker claims a PENDING job as SENDING under an immediate SQLite transaction; it commits before rendering, connecting or sending. Partial unique indexes prevent two queued/sending jobs for the same batch and station, or for the same paid receipt. Multiple workers cannot claim the same row.

Temporary failures opening a network printer connection, including timeouts, refused connections and unreachable hosts, put the same job back in PENDING. The worker waits 3 seconds for the first retry and 10 seconds for the second. The queue saves retry timing across worker restarts, and other eligible jobs can run during the wait. The job becomes FAILED after three unsuccessful attempts. Setup errors also become FAILED.

Successful `sendall` means SENT. Verify physical output with the kitchen or cashier. Once sending may have begun, a failure becomes UNKNOWN and requires an operator to verify delivery before reprinting. A stale claim older than two minutes also becomes UNKNOWN. Manual reprints preserve history and carry a persistent idempotency key, so retrying a lost HTTP response returns the same replacement job. The UI shows the number of attempts and makes manual reprinting available after the job leaves PENDING or SENDING.

## Physical printer setup on the deployment host

1. Reserve a stable private LAN IP for the printer, for example `192.168.1.200`.
2. In Settings choose network mode, enter that IP and TCP port (usually 9100).
3. Select the actual paper width: 80mm / 576 dots for the current kitchen printer, or 58mm / 384 dots for a 58mm printer. These presets select raster mode so notes wrap to the available width. Start with `bitImageRaster`, no cutter, three feed lines. Keep the item and option fonts large.
4. Save, queue a test print, and inspect both the status and actual paper.
5. If the printer requires different commands, select its python-escpos profile and `graphics` or `bitImageColumn`. Match printable dot width to the manual; 58mm alone does not establish command compatibility.
6. Enable cutter commands only for a tested compatible cutter. Text mode and encoding (default gb18030) require explicit printer support; encoding alone does not initialize every Chinese firmware mode. Raster is the supported fallback for Chinese.

python-escpos builds commands into a Dummy buffer before a socket is opened. Configuration errors therefore fail before transmission. Network connection timeout is five seconds and send timeout ten seconds. Internal printer hostnames/public/loopback/link-local addresses are rejected; use the printer's reserved private IP. Kitchen tickets contain large table identifiers, prominent quantities, modifiers, batch/time and total portions, without prices. Each additional batch produces only its newly submitted items.

References used during implementation: [python-escpos printer documentation](https://python-escpos.readthedocs.io/en/latest/user/printers.html). No physical printer has been available on this development workstation; Chinese output, feed, raster command, firmware and cutter compatibility require on-site acceptance.

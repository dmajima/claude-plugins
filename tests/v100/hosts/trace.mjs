// 入口を起こした記録を残す node。PATH の先頭に置くと、配布物のランチャーがこれを見つけて、入口を渡して起こす。
// 配布物を変えずに、「何も届かない」場面でもフックが動いたことと、その終了コードを確かめられる。種類と機能は、引数の最後の 2 つ。
import { execFileSync } from 'node:child_process'
import { chmodSync, existsSync, mkdirSync, readFileSync, rmSync, writeFileSync } from 'node:fs'
import { join } from 'node:path'
import { windows } from './isolate.mjs'

const program = `using System; using System.Diagnostics; using System.IO; using System.Text; using System.Threading;
static class Trace {
  static int Main(string[] args) {
    string here = AppDomain.CurrentDomain.BaseDirectory;
    string real = File.ReadAllText(Path.Combine(here, "real.txt"), Encoding.UTF8).Trim();
    StringBuilder line = new StringBuilder();
    foreach (string arg in args) line.Append(line.Length > 0 ? " " : "").Append('"').Append(arg).Append('"');
    ProcessStartInfo start = new ProcessStartInfo(real, line.ToString());
    start.UseShellExecute = false;
    Process process = Process.Start(start);
    process.WaitForExit();
    string record = (args.Length > 2 ? args[args.Length - 2] + " " + args[args.Length - 1] : "?") + " " + process.ExitCode + "\\n";
    for (int i = 0; i < 50; i++) try { File.AppendAllText(Path.Combine(here, "calls.txt"), record); break; } catch (IOException) { Thread.Sleep(20); }
    return process.ExitCode;
  }
}
`

export function traceNode(folder) {
  mkdirSync(folder, { recursive: true })
  const log = join(folder, 'calls.txt')
  if (windows) {
    writeFileSync(join(folder, 'trace.cs'), program)
    writeFileSync(join(folder, 'real.txt'), process.execPath)
    execFileSync('C:\\Windows\\Microsoft.NET\\Framework64\\v4.0.30319\\csc.exe', ['/nologo', `/out:${join(folder, 'node.exe')}`, join(folder, 'trace.cs')], { windowsHide: true, stdio: 'pipe' })
  } else {
    writeFileSync(join(folder, 'node'), `#!/bin/sh\n'${process.execPath}' "$@"\ncode=$?\nfor item do kind=$feature feature=$item; done\necho "$kind $feature $code" >> '${log}'\nexit $code\n`)
    chmodSync(join(folder, 'node'), 0o755)
  }
  // 前に読んだ後の記録。[{ kind, feature, code }]
  const calls = () => {
    if (!existsSync(log)) return []
    const lines = readFileSync(log, 'utf8').trim().split('\n')
    rmSync(log)
    return lines.map(line => { const [kind, feature, code] = line.split(' '); return { kind, feature, code: Number(code) } })
  }
  return { folder, calls }
}

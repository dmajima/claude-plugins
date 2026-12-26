// bb.sh が診断の開始の前に、フックと同じランチャーから起こす（bb_node_ok）。フックが使う Node.js の版を表示するだけ。
process.stdout.write(`${process.version}\n`)

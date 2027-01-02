// ランチャーと入口の部品が、OS のアカウント情報から求めるホームを、別の場所に差し替える。ホームは環境変数では替えられないので、写しのほうを直す。
// 本物のホームに書かずに、ホームに関わる決まり（目印、PATH から除く範囲）を確かめるために使う。求め方そのものは、launch/ の試験が見る。
import { readFileSync, writeFileSync } from 'node:fs'
import { join } from 'node:path'

// folder は、写しの scripts/_shared/launch。
export function settleHome(folder, home) {
  const values = {
    'launch.sh': ['\naccount_home\n', `\nhome='${home.replaceAll('\\', '/')}'\n`],
    'launch.ps1': ['[Environment]::GetFolderPath([Environment+SpecialFolder]::UserProfile)', `[Text.Encoding]::UTF8.GetString([Convert]::FromBase64String('${Buffer.from(home).toString('base64')}'))`],
    'entry.mjs': ['userInfo().homedir', JSON.stringify(home)]
  }
  for (const [name, [from, to]] of Object.entries(values)) {
    const parts = readFileSync(join(folder, name), 'utf8').split(from)
    if (parts.length !== 2) throw Error(`${name} の、ホームを求める所が変わった`)
    writeFileSync(join(folder, name), parts.join(to))
  }
}

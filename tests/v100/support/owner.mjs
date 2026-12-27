// 所有者の違うリポジトリを、git の試験用の変数で起こす。製品の写しで、git に渡す環境の末尾に差し込んで使う。
// 端末の設定が全てのリポジトリを信頼していても（GitHub Actions の端末やコンテナなど）同じ結果になるように、端末と利用者の設定を読ませない。
// 信頼を渡す側は GIT_CONFIG_COUNT の組を使うので、この 2 つに左右されない。
export const otherOwner = { GIT_TEST_ASSUME_DIFFERENT_OWNER: '1', GIT_CONFIG_NOSYSTEM: '1', GIT_CONFIG_GLOBAL: process.platform === 'win32' ? 'NUL' : '/dev/null' }
const pairs = Object.entries(otherOwner)
// JavaScript のオブジェクト、Python の辞書、Python の名前付きの引数の、中に書く形。
export const otherOwnerProperties = pairs.map(([key, value]) => `${key}: '${value}'`).join(', ')
export const otherOwnerItems = pairs.map(([key, value]) => `"${key}": "${value}"`).join(', ')
export const otherOwnerArguments = pairs.map(([key, value]) => `${key}="${value}"`).join(', ')

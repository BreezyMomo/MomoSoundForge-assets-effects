# SoundForge 音效库

## 2026.12.26-1

- [实录音效目录](https://breezymomo.github.io/MomoSoundForge-assets-effects/2026.12.05-1/recordings-2026.12.26-1.json)包含 350 条录音。修整了 53 条的背景干扰、触发等待、相位、电平、分组或循环等问题。编辑器已随附 SuperCollider 音效时请用这个目录。
- [完整目录](https://breezymomo.github.io/MomoSoundForge-assets-effects/2026.12.05-1/index-2026.12.26-1.json)同时包含原有的 61 个 SuperCollider 音效，共 411 条。
- [来源记录](https://breezymomo.github.io/MomoSoundForge-assets-effects/2026.12.05-1/recording-sources-2026.12.26-1.json)保留 350 条录音的原始来源、许可、审听文件哈希，并列出修改记录和对应的旧版本。原库标注 347 条使用原件，另 3 条使用 Freesound 官方 MP3 试听文件，均标注 CC0 1.0。试听版包括[瓷砖碎裂](https://freesound.org/people/231372/sounds/708904/)、[桌边拨尺](https://freesound.org/people/alienistcog/sounds/124719/)和[长布条撕裂](https://freesound.org/people/Rudmer_Rotteveel/sounds/591525/)。本次修整沿用这些试听音源，未取得无损原件。

两个目录都能独立订阅。新版本号写在文件名中，请使用上面的完整链接。在同一站点目录中，内容相同的音频和图文件仅保留一份。每个旧地址继续返回原来的字节。

## 2026.12.05-1

- [完整目录](https://breezymomo.github.io/MomoSoundForge-assets-effects/2026.12.05-1/index.json)含 411 个经审核的资源，包括 350 条录音与 61 个 SuperCollider 音效。
- [实录音效目录](https://breezymomo.github.io/MomoSoundForge-assets-effects/2026.12.05-1/recordings.json)含独立的 350 条录音。
- [来源记录](https://breezymomo.github.io/MomoSoundForge-assets-effects/2026.12.05-1/recording-sources.json)保留录音的来源、许可和当时采用的版本。

音库按照 `momo.remote-sound-library/v1` 提供完整不可变资源图及录音依赖。完整目录和实录目录分别使用 `momo-soundforge-effects` 和 `momo-soundforge-effects-recordings`。乐器和编辑器原生合成预设由各自的产品或资源包提供。

## 发布及恢复

`release.json` 固定版本标签、附件名称、字节数和 SHA-256。`transport-parts.json` 逐片固定分片附件的哈希和大小。大文件只存放在固定 Release。历史固定版本由主分支完整提交历史恢复，请使用完整克隆。

2026.12.26-1 是基于 2026.12.05-1 的增量附件，包含三份目录及来源文件、53 份新录音和 53 份新资源图。恢复时需要两个版本各自的完整 ZIP 或全套分片。将旧版 12 个分片与新版 2 个分片放入同一个下载目录，用 Python 3.11 或更新版本和 Node.js 22 在本地执行以下命令。

```sh
python3 tools/prepare-pages.py /tmp/soundforge-effects-site --local-archives /path/to/downloads
```

脚本会核验完整包和每片的哈希，先验证基准版本，再将新目录引用的不变依赖从基准包补齐，分别核对四个目录、全部来源、音频与资源图。新版本只添加新文件，重名时会停止。两个版本合计 899,237,007 字节。

如需复现本次增量包，提供已通过上述校验的基准站点目录、经过审核的实录候选目录和逐项处理清单。请使用独立输出目录。

```sh
python3 tools/package-recording-update.py /tmp/soundforge-effects-site/2026.12.05-1 /path/to/candidate /path/to/dispositions.json /tmp/effects-release
```

新版本需使用新的固定标签和文件名。先上传并核对固定附件，再在 Actions 中运行 **Verify and deploy the fixed SoundForge effects catalog**。首先用 `publish=false` 验证，再用 `publish=true` 从 `main` 发布相同版本。部署后核对新旧链接及完整依赖。若下一版本将超出站点容量，须先迁移历史固定文件到有相应容量的服务并验证已有引用。

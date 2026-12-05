# SoundForge 音效库

## 2026.12.05-1

- [完整目录](https://breezymomo.github.io/MomoSoundForge-assets-effects/2026.12.05-1/index.json)含 411 个经审核的资源，包括 350 条录音与 61 个 SuperCollider 音效。
- [实录音效目录](https://breezymomo.github.io/MomoSoundForge-assets-effects/2026.12.05-1/recordings.json)含独立的 350 条录音，供已随编辑器安装 SuperCollider 音效的用户订阅。
- [来源记录](https://breezymomo.github.io/MomoSoundForge-assets-effects/2026.12.05-1/recording-sources.json)保留录音的来源、许可和当时采用的版本。录音采用 CC0 1.0，其中三条为审核采用的官方试听音源。

音库按照 `momo.remote-sound-library/v1` 提供完整不可变资源图及录音依赖。完整目录和实录目录分别使用 `momo-soundforge-effects` 和 `momo-soundforge-effects-recordings`。乐器和编辑器原生合成预设由各自的产品或资源包提供。

## 发布及恢复

`release.json` 固定公开 Release 附件的名称、字节数和 SHA-256。附件包括两个目录、完整音效资源及来源记录。大文件仅存放在固定 Release 附件，网站运行时文件由工作流验证并从附件构建。

有待发布的固定附件时，在 Actions 中运行 **Verify and deploy the fixed SoundForge effects catalog**。首先用 `publish=false` 验证，再用 `publish=true` 在 `main` 发布相同版本。

已有固定附件的本地恢复方式如下。

```sh
python3 tools/prepare-pages.py /tmp/soundforge-effects-site --local-archives /path/to/downloads
```

新版本应固定新的标签与路径。历史固定目录随部署一起重建。接近 GitHub Pages 站点容量时须先迁移历史固定文件到有相应容量的服务并验证已有引用。

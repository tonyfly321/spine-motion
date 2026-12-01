# Corpse_Flower / 食人花六动作案例

本案例展示用现有 Spine 4.1.24 绑定制作的植物怪动作。保留 75 根骨骼、网格、权重、约束、裁切及原静态动画 `animation`，新增以下六个动作。

| 动作 | 时长 | 调用方式 | 表现 | GIF |
|---|---:|---|---|---|
| `idle` | 2.4 秒 | 循环 | 轻缓呼吸、叶片延迟摆动 | [查看](gifs/idle.gif) |
| `idle_special` | 3.6 秒 | 单次 | 抬头、叶片舒展、打哈欠、恢复 | [查看](gifs/idle_special.gif) |
| `walk` | 2.4 秒 | 循环 | 三组根叶交替前送与抓地 | [查看](gifs/walk.gif) |
| `run` | 1.0 秒 | 循环 | 加快交替蹬地、主茎前倾、叶片回弹 | [查看](gifs/run.gif) |
| `hit` | 0.7 秒 | 单次 | 主茎后缩，叶片衰减回弹 | [查看](gifs/hit.gif) |
| `attack` | 1.4 秒 | 单次 | 后收蓄势、张嘴前扑、咬合、恢复 | [查看](gifs/attack.gif) |

GIF 为重复观看预览，单次/循环调用以表格和计划文件为准。GIF 按已完成动画只读渲染，显示帧没有变成新的 Spine 关键帧。

## 查看与编辑

- [skeleton_set.json](skeleton_set.json)：完整 JSON，包含六个新动作和保留的原静态动画。
- [source.json](source.json)：保留原绑定与静态基准的源数据，供结构保留检查。
- `skeleton_set.atlas` 与 `skeleton_set.png`：配套图集；`images/` 为原独立图片。
- [preview.html](preview.html)：已内嵌资源的离线交互预览；下载后在浏览器打开，可切换动作、暂停或重播。
- `plans/`：按动作事件制定的稀疏关键姿势计划。
- `poses/`：每个动作的有限语义关键姿势图。
- `validation/`：结构、稀疏计划及选定姿势的检查记录。

在匹配 Spine 4.1 的编辑器或运行时中导入。配套图集已依据独立图片重排，解决原图集将主茎裁成 440×1 的问题；使用本案例的 atlas/PNG 组合。

行走、奔跑是原地动作，位移由场景控制。三组根叶的支撑后推速度一致；参考场景速度分别约为 32.43、121.62 源坐标单位/秒，实际显示缩放和接触效果需结合场景调整。

## 检查

在仓库根目录运行：

```bash
python -B -X utf8 examples/Corpse_Flower/validate_example.py
```

该工具检查完整结果是否保留源数据，并逐一将六个新动作与其计划进行校验，不求值播放时间网格或生成关键帧。需要保存报告时可指定 `--report-dir`。

制作遵循有限语义事件和当前格式曲线；各通道按自身需要选择事件。新轨道最多 7 个关键帧。结构、计划、循环边界及选定关键姿势已核对，完整编辑器实时播放待确认。

离线 HTML 使用的 Spine 官方运行时条款见 [spine-runtime-LICENSE.txt](spine-runtime-LICENSE.txt)。

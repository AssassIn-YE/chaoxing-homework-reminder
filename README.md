# 学习通作业提醒（本机脚本）

登录学习通，检查未交作业，并在 Windows 右下角弹窗提醒。  
可手动运行，也可在**每天定时**或**锁屏解锁后**自动检查。

> 只读查询：不交作业、不签到、不刷课。非官方接口，平台改版可能失效。

---

## 你能用它做什么

| 入口 | 作用 |
|------|------|
| `done.cmd` / `done.py` | 弹窗提醒**未截止、还能交**的作业（最多 1～2 条，按剩余时间优先） |
| `listall.cmd` / `listall.py` | 打开记事本，查看**全部**未完成作业（已截止 / 未截止分开） |
| `register_task.ps1` | 注册 Windows 定时任务 + 解锁自动检查 |

---

## 环境要求

- Windows 10 / 11
- Python 3.11+（安装时勾选 **Add Python to PATH**）
- 能访问学习通

---

## 一、第一次安装（照着做）

1. 下载或克隆本仓库，解压到任意目录，例如：
   `C:\学习通作业提醒`
2. 打开 **CMD**，进入该目录：

```bat
cd /d C:\学习通作业提醒
```

3. 安装依赖：

```bat
python -m pip install -r requirements.txt
```

4. 复制配置并填写账号：

```bat
copy config.example.yaml config.yaml
```

用记事本打开 `config.yaml`，改成例如：

```yaml
auth_mode: password
username: "你的手机号或学号"
password: "你的密码"
```

保存（`Ctrl+S`）。

> **安全提醒**：`config.yaml` 含密码，不要发给别人，也不要提交到 Git。

---

## 二、日常怎么用

### 1）弹窗提醒（未截止作业）

双击：

`done.cmd`

或在 CMD 里：

```bat
done.cmd
```

约几十秒后，右下角会出现系统通知。  
若当前没有未截止作业，也会提示一句结果（避免以为没跑起来）。

### 2）查看全部未完成作业

双击：

`listall.cmd`

会生成 `logs\all_pending.txt` 并用记事本打开，里面分两块：

- 已截止但未完成  
- 还未截止、仍可提交  

### 3）注册自动检查（推荐）

在项目目录打开 PowerShell：

```powershell
powershell -ExecutionPolicy Bypass -File .\register_task.ps1
```

会注册两个任务：

| 任务名 | 什么时候跑 |
|--------|------------|
| `ChaoxingHomeworkReminder` | 每天 08:00 |
| `ChaoxingHomeworkReminderOnUnlock` | 锁屏/休眠后输入密码进桌面 |

解锁任务可能弹出 UAC，点允许即可。

试跑：

```powershell
Start-ScheduledTask -TaskName "ChaoxingHomeworkReminderOnUnlock"
```

删除：

```powershell
Unregister-ScheduledTask -TaskName "ChaoxingHomeworkReminder" -Confirm:$false
Unregister-ScheduledTask -TaskName "ChaoxingHomeworkReminderOnUnlock" -Confirm:$false
```

---

## 三、弹窗规则（简要）

- 只提醒**未截止**作业；已截止不弹（用 `listall` 看）
- 每次最多 1～2 条，优先剩余时间少的
- 列表若显示「剩余 68 小时…」也能识别
- 解锁触发默认有 15 分钟冷却，防止反复锁屏狂刷

---

## 四、文件说明

```
done.py / done.cmd          弹窗提醒
listall.py / listall.cmd    查看全部未完成
auth.py                     登录
chaoxing.py                 拉课程/作业
priority.py                 截止时间解析与排序
notify.py                   Windows 通知
register_task.ps1           注册定时/解锁任务
config.example.yaml         配置模板（可分享）
config.yaml                 你的真实配置（勿分享）
requirements.txt            Python 依赖
```

---

## 五、常见问题

**Q：双击 done.cmd 没弹窗？**  
A：看 CMD 是否报错；确认已安装依赖并填好 `config.yaml`。若提示「没有未截止作业」，说明当前只剩已截止/时间未知的项，请用 `listall.cmd` 查看。

**Q：提示找不到 python？**  
A：重新安装 Python，勾选加入 PATH，或改用 `py -3 done.py`。

**Q：登录失败？**  
A：核对账号密码；学校若强制统一认证/验证码，可改用 Cookie 模式（见 `cookies.example.txt`）。

**Q：会不会交作业？**  
A：不会。脚本只读取作业列表。

---

## 六、风险说明

- 使用非官方接口，可能因改版失效，也可能触发平台风控
- 建议低频使用（每天 + 解锁），不要短时间反复跑
- 账号与后果自负

---

## 许可

仅供个人学习与提醒使用。请遵守学校与学习通相关规定。

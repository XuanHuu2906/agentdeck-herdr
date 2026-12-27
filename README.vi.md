<p align="center">
  <img src="docs/images/agentdeck-banner.svg" alt="AgentDeck Banner" width="820"/>
</p>

# AgentDeck (Tiếng Việt)

**Không gian làm việc phát triển đa AI Agent tự chủ dành cho Herdr — tích hợp điều phối nhiệm vụ thông minh, bộ nhớ dự án lâu dài, quản lý tài nguyên theo tiến trình thực tế và giao diện Liquid Glass.**

> **Lưu ý:** AgentDeck là dự án mã nguồn mở cộng đồng độc lập xây dựng cho Herdr. Dự án không trực thuộc và không được bảo trợ bởi Herdr, OpenAI, Google, Anthropic hay Apple.

---

## AgentDeck là gì?

AgentDeck mở rộng Herdr Desktop và `herdr-core` thành một không gian làm việc đa Agent hoàn chỉnh trên Linux. Bạn chỉ cần cài đặt một lần bằng `./install.sh`, sử dụng tài khoản AI CLI riêng của mình và điều phối nhiều dự án ngay trên giao diện Liquid Glass mà không phải nhớ cờ dòng lệnh hay cấu hình MCP thủ công.

## Tính năng chính

- **Giao diện Liquid Glass cho Herdr Desktop:** Thanh điều hướng nổi, panel kính mờ, 31 icon SVG nguyên bản, nền Aurora tối ưu GPU, hỗ trợ chế độ **Dashboard / Focus / Split**.
- **Điều phối đa dự án & tự nhận diện công nghệ:** Đăng ký dự án từ metadata (Java/Spring, Node/React/Vite, Python/FastAPI/ML, Docker, CSDL) mà không chạy script hay làm bẩn `git status`.
- **8 vai trò Agent chuyên biệt:** Leader, Architect, Backend Developer, Frontend Developer, ML Engineer, Code Reviewer (chỉ đọc), Tester và DevOps Engineer.
- **Bộ nhớ dự án lâu dài (Project Memory):** Lưu ngoài thư mục mã nguồn, ghi nguyên tử có khóa file, tự phục hồi file hỏng, lọc secret và phát hiện lệch Git; hỗ trợ tiếp tục phiên làm việc trước với Leader mới.
- **Đồ thị nhiệm vụ & tự sửa lỗi có kiểm soát:** Chống vòng lặp phụ thuộc, chặn xung đột file, giới hạn sửa lỗi tối đa 2 vòng và chặn hoàn thành giả khi thiếu bằng chứng test.
- **MCP báo cáo về đúng Agent cha:** Chỉ mở duy nhất công cụ `report_to_parent`, xác minh danh tính cha–con qua Linux `/proc`.
- **Quản lý tài nguyên thực tế:** Đo RSS/PSS/CPU toàn bộ cây tiến trình, kiểm tra ngưỡng RAM trống (`2048 MiB`) và áp lực bộ nhớ Linux (PSI), tự xếp hàng khi chạm trần.
- **Tùy chọn Auto Local Commit (Manual Push):** Mặc định **TẮT** cho người dùng public; có thể bật riêng theo từng dự án trong *Project Settings*, bảo toàn staged changes của người dùng và không bao giờ tự `git push`.

## Cài đặt nhanh

```bash
git clone https://github.com/XuanHuu2906/agentdeck-herdr.git
cd agentdeck-herdr
./install.sh
agentdeck doctor
```

Kích hoạt giao diện Liquid Glass trên Herdr Desktop:

```bash
herdr-app do layout.switch '{"name":"agentdeck-liquid-glass"}'
```

## Cấu hình mặc định an toàn (Public Defaults)

- Execution Profile mặc định: `balanced` (tối đa 1 Worker/dự án).
- Giới hạn tài nguyên: tối đa `4` Agent hoạt động, `2` dự án song song, `2` vòng sửa lỗi, tối thiểu `2048 MiB` RAM trống.
- `auto_commit = false`, `auto_push = false`, `auto_deploy = false`, báo cáo MCP tự động ở chế độ **opt-in**, **không thu thập telemetry**.
- Không bao giờ tự bật `--dangerously-skip-permissions`, `--yolo` hay quyền wildcard.

## Nền tảng & Provider hỗ trợ

- **Nền tảng kiểm thử chính:** Linux `x86_64` — **Fedora Workstation** (Python 3.10+, Git, Herdr Desktop `0.1.21`, `herdr-core 0.1.23`). Windows và macOS hiện chưa được hỗ trợ do MCP dùng `/proc` của Linux.
- **AI CLI (người dùng tự cài và đăng nhập):** Antigravity CLI (`agy`), OpenAI Codex CLI (`codex`), Claude Code (`claude` — tùy chọn, chưa kiểm thử trong `0.1.0-beta`).

## Gỡ cài đặt & Cập nhật

- Cập nhật từ bản mã nguồn mới: `./update.sh` (giữ nguyên cấu hình và Project Memory).
- Gỡ cài đặt an toàn (chỉ xóa thành phần của AgentDeck theo manifest): `./uninstall.sh`.

## Tài liệu chi tiết & Giấy phép

- Xem bản tiếng Anh đầy đủ tại [README.md](README.md) và thư mục [docs/](docs/).
- Giấy phép: **Apache License 2.0** ([LICENSE](LICENSE), [NOTICE](NOTICE), [THIRD_PARTY_NOTICES.md](THIRD_PARTY_NOTICES.md)).

# Quick Start

1. **Verify your setup:**
   ```bash
   agentdeck doctor
   ```
2. **Switch Herdr Desktop to the AgentDeck Liquid Glass layout:**
   ```bash
   herdr-app do layout.switch '{"name":"agentdeck-liquid-glass"}'
   ```
3. **Register a project:** Click **+** in the Projects sidebar (or run `agentdeck project register ~/projects/atlas-api --profile balanced`).
4. **Launch a Leader and assign a task:** Click **New Task** in the top bar (or run `agentdeck task create --dispatch --project atlas-api --title "..." --description "..."`).
5. **Resume later:** Click **Continue Last Session** on the project menu or run `agentdeck project continue atlas-api`.

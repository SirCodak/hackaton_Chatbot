# Azure SQL DB Checkpoints Configuration

This document explains how to configure and use Azure SQL DB checkpoints for persistent conversation state in the SQL Chatbot.

## Overview

The application now uses a custom `AzureSqlCheckpointSaver` implementation to store conversation checkpoints in Azure SQL Database instead of memory. This provides:

- **Persistent conversations**: Conversations survive application restarts
- **Scalable storage**: Leverages Azure SQL Database for reliable storage
- **Thread management**: Multiple conversation threads with unique identifiers

## Database Tables

The following tables are created in the `PERSISTENCE` schema:

### CHECKPOINTS
```sql
CREATE TABLE PERSISTENCE.CHECKPOINTS (
    thread_id NVARCHAR(100) NOT NULL,
    checkpoint_ns NVARCHAR(100) NOT NULL DEFAULT '',
    checkpoint_id NVARCHAR(100) NOT NULL,
    parent_checkpoint_id NVARCHAR(100),
    type NVARCHAR(255),
    [checkpoint] VARBINARY(MAX) NOT NULL,
    metadata VARBINARY(MAX) NOT NULL,
    PRIMARY KEY (thread_id, checkpoint_ns, checkpoint_id)
);
```

### CHECKPOINT_BLOBS
```sql
CREATE TABLE PERSISTENCE.CHECKPOINT_BLOBS (
    thread_id NVARCHAR(100) NOT NULL,
    checkpoint_ns NVARCHAR(100) NOT NULL DEFAULT '',
    checkpoint_id NVARCHAR(100) NOT NULL,
    blob_id NVARCHAR(100) NOT NULL,
    type NVARCHAR(255) NOT NULL,
    blob VARBINARY(MAX),
    PRIMARY KEY (thread_id, checkpoint_ns, checkpoint_id, blob_id)
);
```

### CHECKPOINT_WRITES
```sql
CREATE TABLE PERSISTENCE.CHECKPOINT_WRITES (
    thread_id NVARCHAR(100) NOT NULL,
    checkpoint_ns NVARCHAR(100) NOT NULL DEFAULT '',
    checkpoint_id NVARCHAR(100) NOT NULL,
    task_id NVARCHAR(100) NOT NULL,
    idx INT NOT NULL,
    channel NVARCHAR(255) NOT NULL,
    type NVARCHAR(255),
    value VARBINARY(MAX),
    PRIMARY KEY (thread_id, checkpoint_ns, checkpoint_id, task_id, idx)
);
```

## Environment Configuration

Add these variables to your `.env` file:

```env
# --- Checkpoint Configuration ---
# Schema where checkpoint tables are located
CHECKPOINT_SCHEMA=PERSISTENCE
# Table names for checkpoints
CHECKPOINT_TABLE_NAME=CHECKPOINTS
CHECKPOINT_BLOBS_TABLE_NAME=CHECKPOINT_BLOBS
CHECKPOINT_WRITES_TABLE_NAME=CHECKPOINT_WRITES
```

## Usage

### Starting a Threaded Conversation

```bash
# Create a new named thread
python main.py --threaded --thread-name "my-conversation"

# Create an anonymous thread
python main.py --threaded
```

### Interactive Commands

When running in threaded mode, you can use these commands:

- `history` - View conversation history for the current thread
- `threads` - List all active named threads
- `checkpoint-info` - Display checkpoint configuration details
- `exit` or `quit` - Exit the application

### Example Session

```bash
$ python main.py --threaded --thread-name "database-analysis"
✓ Azure SQL DB checkpoint saver initialized successfully
Created new thread: database-analysis (ID: a1b2c3d4...)
Interactive Threaded SQL Chatbot
Commands: 'exit'/'quit' to stop, 'history' to see conversation, 'threads' to list active threads, 'checkpoint-info' to see checkpoint configuration

> What tables are available in the database?
[Agent processes query and responds...]

> checkpoint-info
--- Checkpoint Configuration ---
- server: your-server.database.windows.net
- database: your-database
- schema: PERSISTENCE
- checkpoint_table: CHECKPOINTS
- blobs_table: CHECKPOINT_BLOBS
- writes_table: CHECKPOINT_WRITES
--- End Configuration ---

> history
--- Conversation History ---
1. Human: What tables are available in the database?
2. AI: Based on the database schema, here are the available tables...
--- End History ---
```

## Error Handling

If the Azure SQL DB checkpoint initialization fails, the application will:

1. Display an error message
2. Fall back to memory-based checkpointing (MemorySaver)
3. Continue operating normally (conversations won't persist across restarts)

## Troubleshooting

### Connection Issues

If you see "Failed to initialize Azure SQL DB checkpoint saver":

1. Verify your Azure SQL connection parameters in `.env`:
   - `AZURE_SQL_SERVER`
   - `AZURE_SQL_DATABASE`
   - `AZURE_SQL_USER`
   - `AZURE_SQL_PASSWORD`

2. Ensure the checkpoint tables exist in the database
3. Verify the user has read/write permissions on the `PERSISTENCE` schema

### Table Creation

The checkpoint tables must be created manually before first use. Run the SQL scripts provided above in your Azure SQL Database.

### Schema Permissions

Ensure your database user has the following permissions:
- `SELECT`, `INSERT`, `UPDATE`, `DELETE` on checkpoint tables
- Access to the `PERSISTENCE` schema

## Benefits

- **Conversation Continuity**: Resume conversations after application restarts
- **Multi-Session Support**: Multiple users can have separate conversation threads
- **Audit Trail**: All conversation checkpoints are stored for analysis
- **Scalability**: Leverages Azure SQL Database's scalability and reliability

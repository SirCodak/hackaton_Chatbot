# Threading Usage Guide

## Overview

The SQL Chatbot now supports **threaded conversations** that maintain context and conversation history across multiple interactions. This allows for more natural, continuous conversations with the AI agent.

## Key Features

- **Conversation Persistence**: Each thread maintains its own conversation history
- **Multiple Concurrent Threads**: Support for multiple named conversation sessions
- **Backward Compatibility**: Legacy mode still available without threading
- **Thread Management**: Create, list, and manage conversation threads

## Usage

### Basic Threaded Mode

```bash
# Start interactive threaded session
python main.py --threaded

# Start named thread session
python main.py --threaded --thread-name "data_analysis"

# Single query in threaded mode
python main.py --threaded --thread-name "quick_query" "What tables are available?"
```

### Legacy Mode (Default)

```bash
# Traditional mode without threading (default)
python main.py

# Single query in legacy mode
python main.py "Show me table schemas"
```

## Interactive Commands

When running in threaded interactive mode, you have access to special commands:

- `history` - View conversation history for current thread
- `threads` - List all active named threads
- `exit` or `quit` - Exit the chatbot

## Examples

### Example 1: Continuous Data Analysis

```bash
python main.py --threaded --thread-name "sales_analysis"
```

```
> What tables contain sales data?
[AI shows available sales tables]

> Show me the schema of the sales table you mentioned
[AI shows schema, remembering the previous context]

> Now get the top 10 sales records from last month
[AI queries based on the established context]
```

### Example 2: Multiple Concurrent Sessions

**Terminal 1:**
```bash
python main.py --threaded --thread-name "user_analysis"
> How many users do we have?
```

**Terminal 2:**
```bash
python main.py --threaded --thread-name "product_analysis"  
> What products are most popular?
```

Each session maintains its own independent conversation context.

### Example 3: Resuming Previous Conversations

```bash
# First session
python main.py --threaded --thread-name "monthly_report"
> Generate monthly sales summary
[AI provides summary]
> exit

# Later, resume the same thread
python main.py --threaded --thread-name "monthly_report"
> Can you also include the customer breakdown from that summary?
[AI remembers the previous monthly sales summary context]
```

## Technical Implementation

### Architecture

- **ThreadManager**: Core class managing conversation threads
- **LangGraph Integration**: Uses LangGraph's checkpointer for state persistence
- **MemorySaver**: In-memory storage for conversation history
- **Backward Compatibility**: Original agent still available

### Key Components

1. **`sql_agent/thread_manager.py`**: Main threading logic
2. **`sql_agent/agent.py`**: Updated with `build_threaded_sql_agent()`
3. **`main.py`**: Enhanced with argument parsing and threading support

### Thread Lifecycle

1. **Creation**: Thread created with unique UUID
2. **Persistence**: Conversation state maintained in memory
3. **Context**: Each message includes full conversation history
4. **Cleanup**: Threads garbage collected when no longer referenced

## Testing

Run the test suite to verify threading functionality:

```bash
python test_threading.py
```

This tests:
- Basic threading functionality
- Multiple concurrent threads
- Thread persistence across interactions

## Migration from Legacy

Your existing usage patterns continue to work unchanged:

```bash
# This still works exactly as before
python main.py
python main.py "your query here"
```

To enable threading, simply add the `--threaded` flag:

```bash
# Enhanced with conversation memory
python main.py --threaded
python main.py --threaded "your query here"
```

## Best Practices

1. **Use Named Threads**: For important analysis sessions, use `--thread-name` for easy resumption
2. **Check History**: Use `history` command to review conversation context
3. **Multiple Sessions**: Use different thread names for different analysis topics
4. **Legacy for Scripts**: Use legacy mode for automated scripts that don't need conversation context

## Troubleshooting

### Common Issues

1. **Import Errors**: Ensure `langgraph>=0.2.0` is installed
2. **Memory Usage**: Threads are stored in memory; restart if memory becomes an issue
3. **Context Loss**: Verify you're using the same `--thread-name` to resume conversations

### Debug Mode

For debugging, you can inspect thread state:

```python
from sql_agent.agent import build_threaded_sql_agent

thread_manager = build_threaded_sql_agent()
threads = thread_manager.list_active_threads()
print(threads)
```

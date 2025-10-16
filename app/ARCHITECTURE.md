# Simplified Device Architecture

## Overview
The device has been refactored to use a simple, object-oriented architecture that eliminates redundancy and makes the code easier to understand and maintain.

## Core Components

### 1. Mode Classes (`mode/online.py`, `mode/offline.py`)
- **Separate mode handlers** for online and offline operations
- Each mode handles its specific functionality and event subscriptions
- Direct switching logic implemented in main.py
- Simplified architecture without intermediate mode manager

### 2. NetworkManager (`connectivity/network_manager.py`)
- **Unified network management** including QR provisioning
- Handles WiFi scanning, connection, and monitoring
- Integrates QR code detection and WiFi connection
- Replaces separate network.py and qr_provisioning.py functionality

### 3. Main Application (`main.py`)
- **Simplified entry point** with direct mode switching logic
- Creates core components and starts the system
- Implements while loop for continuous online/offline mode switching
- Direct integration with NetworkManager for connectivity checks

## Key Improvements

### Eliminated Redundancy
- ❌ **Removed**: ModeManager (redundant wrapper class)
- ❌ **Removed**: Intermediate mode management layer
- ❌ **Simplified**: Direct mode switching in main loop
- ❌ **Removed**: Unnecessary abstraction layer

### Simplified Architecture
- ✅ **Direct mode switching** in main loop
- ✅ **Unified NetworkManager** handles all network operations
- ✅ **Separate mode classes** for online/offline functionality
- ✅ **Reduced complexity** by eliminating mode manager wrapper

### Benefits
1. **Easier to understand**: Clear separation of concerns
2. **Easier to maintain**: Single source of truth for each functionality
3. **Easier to extend**: Add new features by extending existing classes
4. **Better performance**: Eliminated duplicate network monitoring
5. **Cleaner code**: Removed redundant event subscriptions and handlers

## Usage

The system now works with direct mode switching:

```python
# Create mode instances
offline_mode = OfflineMode(bus, tts, session_store, camera)
online_mode = OnlineMode(bus, tts, session_store, camera)

# Main loop handles mode switching
while True:
    is_online = network_manager.is_online()
    
    if is_online and current_mode != online_mode:
        # Switch to online mode
        if current_mode and hasattr(current_mode, 'stop'):
            current_mode.stop()
        current_mode = online_mode
        online_mode.start()
        
    elif not is_online and current_mode != offline_mode:
        # Switch to offline mode
        if current_mode and hasattr(current_mode, 'stop'):
            current_mode.stop()
        current_mode = offline_mode
        offline_mode.start()
```

## File Structure
```
app/
├── main.py                    # Entry point with direct mode switching
├── core/
│   ├── bus.py                 # Event bus system
│   ├── config.py              # Configuration settings
│   └── ...                    # Other core files
├── connectivity/
│   ├── network_manager.py     # Unified network management
│   └── qr_provisionong.py     # QR parsing utilities
└── mode/
    ├── online.py              # Online mode handler
    └── offline.py             # Offline mode handler
```

The architecture is now much simpler and more maintainable while preserving all original functionality.

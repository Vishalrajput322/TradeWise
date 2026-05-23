# Live Charts Feature - Implementation Guide

## Overview
Added a new **📈 Live Charts** tab to the Neon Quant Console that displays real-time candlestick charts with your MA crossover strategy overlays and buy/sell signals.

## What's New

### 1. **New Tab Interface**
- **📊 Console Tab**: Original dashboard with bot status, market hours, and live logs
- **📈 Live Charts Tab**: New real-time chart visualization showing:
  - Candlestick price action (green for up, magenta for down)
  - Fast MA (cyan line)
  - Slow MA (magenta line)  
  - Buy/Sell signal markers (triangle up/down)
  - Auto-refresh every 2 seconds

### 2. **New Files Created**

#### `core/data_export.py`
- `DataExporter` class that exports real-time bar data to JSON
- Exports buy/sell signals with timestamp and price
- Data written to `logs/live_bars.json` and `logs/live_signals.json`
- Called automatically from main bot process

#### `ui_charts.py`
- `ChartWidget` class for chart visualization
- Uses matplotlib for candlestick rendering
- Symbol selector dropdown for multi-symbol trading
- Real-time data reading from export files
- 2-second auto-refresh timer

### 3. **Modified Files**

#### `ui.py`
- Added `QTabWidget` to main window
- Integrated `ChartWidget` as second tab
- Updated styling for cyberpunk aesthetic consistency

#### `main.py`
- Added `DataExporter` import and initialization
- Calls `data_exporter.export_bars()` after each bar ingestion
- Exports buy/sell signals with price and timestamp
- No changes to trading logic or execution

## How to Use

### 1. **Start the Bot**
```bash
python ui.py
```

### 2. **Monitor Strategy**
- **Console Tab**: View bot status, countdown timer, market hours, logs
- **Charts Tab**: 
  - Click the **Charts** tab to view live candlesticks
  - Use dropdown to select different symbols
  - Charts auto-update every 2 seconds
  - Click **Refresh Chart** button to force immediate update

### 3. **Chart Elements**
- **Candlesticks**: Green (close > open), Magenta (close < open)
- **Fast MA** (cyan): Quick-moving average for recent trend
- **Slow MA** (magenta): Slower-moving average for overall trend  
- **Buy Signal** (green triangle): MA crossover BUY signal
- **Sell Signal** (magenta triangle): MA crossover SELL signal
- **Time Labels**: X-axis shows time in HH:MM format

## Technical Details

### Data Flow
1. Bot runs (subprocess) → ingests live bars from Alpaca
2. Bar ingestion → `DataManager` processes bars
3. Signal computation → `SignalEngine` computes MA crossover
4. Export step → `DataExporter` writes bars + signals to JSON
5. UI reads → `ChartWidget` reads JSON and renders matplotlib chart

### Real-time Sync
- Bot writes data to `logs/live_bars.json` (latest 200 bars per symbol)
- Bot writes signals to `logs/live_signals.json` (latest signal per symbol)
- UI polls files every 2 seconds and re-renders
- No inter-process communication overhead

### Performance
- Minimal CPU impact (JSON I/O every bar, matplotlib render every 2s)
- File-based approach is reliable and crash-safe
- 200-bar rolling window per symbol for chart context
- Memory efficient

## Customization

### Change Chart Refresh Rate
In `ui_charts.py`, line ~50:
```python
self.timer.start(2000)  # Change 2000 to your desired milliseconds
```

### Change Bar History Window
In `core/data_export.py`, line ~28:
```python
def __init__(self, export_dir: Path, max_bars_per_symbol: int = 200):
    # Change 200 to your desired history length
```

### Modify Chart Appearance
In `ui_charts.py`, `_draw_candlestick_chart()` method:
- Colors: Modify `#20F7B6` (green), `#FF2F92` (magenta), `#25F4EE` (cyan)
- Line widths: Change `linewidth=2` parameters
- Signal marker sizes: Change `s=300` (marker size)

## Troubleshooting

### Charts Not Updating
1. Verify bot is running (`BOT ONLINE` badge in Console)
2. Check `logs/` folder exists
3. Ensure `logs/live_bars.json` is being written
4. Click "Refresh Chart" button manually

### No Data on Chart
- Wait for bot to warm up (slow_ma_period bars needed)
- Switch symbols in dropdown
- Check `Console` tab logs for errors

### Window Size Issues
- Minimum window size is now 1400×900
- Resize window to make charts larger
- Charts will auto-scale with window

## Testing the Feature

1. **With Paper Trading**:
   ```bash
   python ui.py
   # Click START BOT, go to Charts tab
   ```

2. **With Live Data** (requires --live flag):
   ```bash
   # In UI, click START BOT with "Enable live mode" checkbox
   # Click Charts tab to monitor live strategy
   ```

3. **Manual Testing**:
   ```bash
   # Start bot with: python main.py
   # Run UI separately: python ui.py
   # Charts should appear with live data
   ```

## Integration Notes

- Charts work independently of bot process
- If bot crashes, charts remain visible (frozen at last data)
- Restart bot to resume live chart updates
- Data persists in `logs/` for post-session analysis
- No database required—pure file-based approach

## Future Enhancements

Potential improvements:
- Add volume subplot below price chart
- Support for multiple timeframes (1m, 5m, 15m)
- Historical playback mode
- P&L chart overlay
- Trade entry/exit level display
- Performance metrics panel

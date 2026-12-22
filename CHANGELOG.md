# Changelog

All notable changes to this project will be documented in this file.

The format is based on [Keep a Changelog](https://keepachangelog.com/en/1.1.0/).

## v0.2.0 (2026-12-22)

### 🚨 Breaking changes

- ESP32-C3 RMT signals renamed in pin configs:
RMT{n}\_TX -> RMT_SIG_OUT{n}, RMT{n}\_RX -> RMT_SIG_IN{n};
ESP32-C6 RMT_SIG_IN2/3 and RMT_SIG_OUT2/3 removed (not on the chip). *(Peter Dragun - 2a2aca0)*
- I2S data pin names changed in pin configs:
I2Sn_SD -> I2SnO_SD (TX) / I2SnI_SD (RX);
ESP32-C3/C6/H2 I2S0_SDA -> I2SO_SD / I2SI_SD;
ESP32-P4 LP_I2S_SD -> LP_I2SI_SD. *(Peter Dragun - 6f0fdef)*
- I2S clock signal names changed in pin configs:
ESP32-C3/C6/H2 I2S0_WS, I2S0_CLK -> I2S_WS, I2S_BCK (new optional I2S_MCLK);
ESP32-S3/P4 I2Sn_CLK -> I2Sn_BCK (new optional I2Sn_MCLK);
ESP32-P4 LP_I2S_CLK -> LP_I2S_BCK;
ESP32/S2 configs now require I2Sn_BCK. *(Peter Dragun - 93b0e8e)*

### ✨ New Features

- **i2s**: Add full-duplex data pins and direction-aware I2S modes *(Peter Dragun - 6f0fdef)*
- Add support for ESP32-S31 *(Peter Dragun - d273244)*
- Added supported target listing command *(Jakub Kocka - 835a713)*
- Add interactive AI agent *(Peter Dragun - 199e057)*
- Add list of features for each chip *(Peter Dragun - 13d1431)*
- Add MCP server for AI integration *(Peter Dragun - 0d6c015)*
- Use rich in list-pins output for better readability *(Peter Dragun - e425121)*
- Rename script alias from espins_cli to espins-cli *(Peter Dragun - e7ff854)*
- Use rich_click instead of click *(Peter Dragun - 457d236)*
- Add support for ESP32-P4 *(Peter Dragun - 140a464)*

### 🐛 Bug Fixes

- **packaging**: Include target YAML and resource files in package data *(Peter Dragun - 4a08225)*
- **rmt**: Align RMT signals with the TRM *(Peter Dragun - 2a2aca0)*
- **twai**: Make optional TWAI signals optional on every chip *(Peter Dragun - f50394b)*
- **i2s**: Align I2S clock signal names and make clock outputs optional *(Peter Dragun - 93b0e8e)*
- **esp32p4**: fix EMAC signal names *(Peter Dragun - f0f4004)*
- **ledc**: Unify LEDC pins naming and channels on esp32 *(Peter Dragun - d73d5ce)*
- Declare the license as an SPDX expression *(Peter Dragun - 0e68c3f)*
- Add missing RCV to yaml file and note unfinished work on USB PHY *(Peter Dragun - bd90439)*
- Change ADC2 Wi-Fi warning to a per-chip flag *(Peter Dragun - 81584b1)*
- JTAG peripheral pin assignment *(Peter Dragun - b470f96)*
- Logger singleton initialization *(Peter Dragun - 03f1ed6)*
- Assign I2S clock pin *(Peter Dragun - 7f3aaef)*
- Fixed asyncio deprecation warning for Python 3.14 *(Jakub Kocka - e558a33)*
- Marked ESP32-S2 GPIO46 as input-only *(FelixKunzJr - 94793db)*
- Add check for peripherals without modes *(Peter Dragun - 52159f2)*
- Fix optional pins for USB and TWAI peripherals *(Peter Dragun - 6f5fb96)*
- Properly handle EMAC peripheral pins and modes *(Peter Dragun - 848c23c)*
- Properly handle PARLIO peripheral optional and required pins *(Peter Dragun - 5bd57e2)*
- Properly handle LCDCAM peripheral optional and required pins *(Peter Dragun - 3838c40)*
- Allow UART and SPI to be used also one way mode *(Peter Dragun - 786e3b7)*
- Fix SDIO pins for ESP32 *(Peter Dragun - 96b9e0f)*

### 📖 Documentation

- Fix README paths and use absolute GitHub URLs *(Peter Dragun - d0fb98b)*
- Updated documentation files for better user experience *(Jakub Kocka - e93f48c)*
- Add API usage to README *(Peter Dragun - 0f5b297)*

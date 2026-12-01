# SPDX-FileCopyrightText: 2024-2026 Espressif Systems (Shanghai) CO LTD
# SPDX-License-Identifier: Apache-2.0
from itertools import chain
from typing import cast

import pytest
from click import Command
from click.testing import CliRunner

from esp_gpio_tool_cli.__main__ import main as espins_cli
from esp_gpio_tool_cli.checker import run_check
from esp_gpio_tool_cli.chip import ESP
from esp_gpio_tool_cli.chip import SUPPORTED_CHIPS
from esp_gpio_tool_cli.logger import Logger
from esp_gpio_tool_cli.peripheral import I2S

Logger().use_unicode(False)


def run(config: str) -> list[str]:
    """Run the checker with the given config and log returned file"""
    out = run_check(config)
    # newline to separate the output from test name
    print('\n' + '\n'.join(out))
    return out


def test_repeated_logger_construction_preserves_state() -> None:
    logger = Logger()
    previous_output = logger.output
    previous_unicode = logger._unicode

    try:
        logger.output = []
        logger.use_unicode(False)
        logger.note('buffered message')

        repeated_logger = Logger()

        assert repeated_logger is logger
        assert repeated_logger._unicode is False
        assert repeated_logger.get_output() == ['Note: buffered message']
    finally:
        logger.output = previous_output
        logger.use_unicode(previous_unicode)


def test_missing_chip() -> None:
    config = """
    36: ADC1_CH0
    37: ADC1_CH1
    """
    out = run(config)
    assert 'Warning: Chip name not found in input file. Assuming ESP32.' in out


def test_invalid_chip() -> None:
    config = """
    chip: foo
    0: ADC1_CH0
    1: ADC1_CH1
    """
    with pytest.raises(SystemExit) as exc_info:
        run(config)
    assert exc_info.value.args[0] == f"Error: Invalid chip: 'foo'. Supported chips: {SUPPORTED_CHIPS}."


@pytest.mark.parametrize('chip', SUPPORTED_CHIPS)
def test_duplicate_pin(chip: str) -> None:
    config = f"""
    chip: {chip}
    0: ADC1_CH0
    0: TOUCH1
    """
    with pytest.raises(SystemExit) as exc_info:
        run(config)
    assert exc_info.value.args[0] == "Error: Invalid format: Duplicate '0' key found in YAML."


def test_valid_config() -> None:
    config = """
    chip: esp32
    36: ADC1_CH0
    37: ADC1_CH1
    """
    result = run(config)
    assert 'All checks passed.' in result


def test_valid_config_multiple_functions() -> None:
    config = """
    chip: esp32
    36: ADC1_CH0
    3: [LEDC_HS_SIG_OUT0, LEDC_HS_SIG_OUT1, RMT_SIG_IN0]
    """
    result = run(config)
    assert (
        'Warning: Pin 3 has been used multiple times, reusing pins is not recommended. '
        'Assigned functions: LEDC_HS_SIG_OUT0, LEDC_HS_SIG_OUT1, RMT_SIG_IN0' in result
    )


@pytest.mark.parametrize('chip', SUPPORTED_CHIPS)
def test_jtag_signals_are_assignable_on_every_chip(chip: str) -> None:
    esp = ESP(chip)
    signals = ('MTCK', 'MTDO', 'MTMS', 'MTDI')
    config: dict[str | int, str] = {'chip': chip}

    for signal in signals:
        matching_pins = [pin.pin for pin in esp.gpios.values() if signal in pin.functions]
        assert matching_pins, f'{signal} is not assigned to a GPIO on {chip}'
        config[matching_pins[0]] = signal

    assert not any(message.startswith('Error:') for message in run_check(config))


def test_invalid_pin_format() -> None:
    config = """
    chip: esp32
    0: INVALID_FUNCTION
    """
    out = run(config)
    assert 'Error: Function INVALID_FUNCTION not found in peripherals for esp32.' in out


def test_wrong_pin_function() -> None:
    config = """
    chip: esp32
    0: ADC1_CH0
    """
    out = run(config)
    assert 'Error: Pin 0 does not support function ADC1_CH0.' in out


def test_nonexisting_pin() -> None:
    config = """
    chip: esp32
    24: ADC1_CH0
    """
    out = run(config)
    assert 'Error: Pin 24 not found for esp32.' in out


def test_wrong_function_correct_prefix() -> None:
    config = """
    chip: esp32
    36: ADC1_FOO
    """
    out = run(config)
    assert 'Error: Function ADC1_FOO not found in peripheral ADC.' in out


def test_output_notsupported() -> None:
    config = """
    chip: esp32
    36: OUTPUT
    """
    out = run(config)
    assert 'Error: Pin 36 does not support output mode.' in out


def test_output_notsupported_esp32s2_gpio46() -> None:
    # ESP32-S2 Series Datasheet, section 4.2.1.1: "Except for GPIO46 (input only),
    # all digital IO pins are bi-directional"; Table 2-3 lists GPIO46 as type "I".
    config = """
    chip: esp32s2
    46: OUTPUT
    """
    out = run(config)
    assert 'Error: Pin 46 does not support output mode.' in out


def test_adc2_wifi_warning() -> None:
    config = """
    chip: esp32s3
    11: ADC2_CH0
    """
    out = run(config)
    assert 'Warning: ADC2 cannot be used in combination with Wi-Fi.' in out


def test_adc2_no_wifi_warning_without_wifi_conflict() -> None:
    # ESP32-P4 has ADC2 but does not set ADC.wifi_conflict (SAR ADC2 is not shared with Wi-Fi).
    config = """
    chip: esp32p4
    49: ADC2_CH0
    """
    out = run(config)
    assert 'Warning: ADC2 cannot be used in combination with Wi-Fi.' not in out


def test_I2S_clk() -> None:
    config = """
    chip: esp32
    21: I2S0_CLK
    19: I2S0_BCK
    22: I2S0_WS
    23: I2S0O_SD
    """
    out = run(config)
    assert 'Error: Pin 21 does not support CLK_OUT, which is required for I2S0_CLK.' in out


def test_I2S_clk_on_clk_out_pin() -> None:
    out = run_check(
        {
            'chip': 'esp32',
            0: 'I2S0_CLK',
            19: 'I2S0_BCK',
            22: 'I2S0_WS',
            23: 'I2S0O_SD',
            25: 'I2S0I_SD',
        }
    )

    assert not any(message.startswith('Error:') for message in out)


def test_I2S_without_optional_clk() -> None:
    out = run_check(
        {
            'chip': 'esp32',
            19: 'I2S0_BCK',
            22: 'I2S0_WS',
            23: 'I2S0O_SD',
            25: 'I2S0I_SD',
        }
    )

    assert out == ['All checks passed.']


def test_I2S_assignment_without_assigned_pins() -> None:
    out = run_check(
        {
            'chip': 'esp32c3',
            3: 'I2S_BCK',
            10: 'I2S_WS',
            11: 'I2SO_SD',
            1: 'I2SI_SD',
        }
    )

    assert out == ['All checks passed.']


def test_I2S_optional_mclk() -> None:
    out = run_check(
        {
            'chip': 'esp32c3',
            1: 'I2S_MCLK',
            3: 'I2S_BCK',
            10: 'I2S_WS',
            11: 'I2SO_SD',
            0: 'I2SI_SD',
        }
    )

    assert out == ['All checks passed.']


@pytest.mark.parametrize(
    'chip, pins, missing',
    [
        ('esp32', {22: 'I2S0_WS', 23: 'I2S0O_SD', 25: 'I2S0I_SD'}, 'I2S0_BCK'),
        ('esp32s2', {1: 'I2S0_BCK', 3: 'I2S0O_SD', 4: 'I2S0I_SD'}, 'I2S0_WS'),
        ('esp32c3', {3: 'I2S_BCK', 11: 'I2SI_SD'}, 'I2S_WS'),
        ('esp32s3', {4: 'I2S1_MCLK', 5: 'I2S1_WS', 6: 'I2S1O_SD', 7: 'I2S1I_SD'}, 'I2S1_BCK'),
    ],
)
def test_I2S_missing_required_pin(chip: str, pins: dict[int, str], missing: str) -> None:
    out = run_check({'chip': chip, **pins})

    assert f'Error: Required function {missing} from peripheral I2S is not assigned to any pin.' in out
    assert not any(clk in message for message in out for clk in ('_MCLK from peripheral', '_CLK from peripheral'))


@pytest.mark.parametrize(
    'chip, pins',
    [
        ('esp32s2', {1: 'I2S0_BCK', 2: 'I2S0_WS', 3: 'I2S0O_SD', 5: 'I2S0I_SD'}),
        ('esp32s2', {1: 'I2S0_BCK', 2: 'I2S0_WS', 3: 'I2S0O_SD', 5: 'I2S0I_SD', 4: 'I2S0_CLK'}),
        ('esp32s3', {4: 'I2S0_BCK', 5: 'I2S0_WS', 6: 'I2S0O_SD', 8: 'I2S0I_SD'}),
        ('esp32s3', {4: 'I2S0_BCK', 5: 'I2S0_WS', 6: 'I2S0O_SD', 8: 'I2S0I_SD', 7: 'I2S0_MCLK'}),
        ('esp32p4', {20: 'I2S2_BCK', 21: 'I2S2_WS', 22: 'I2S2O_SD', 24: 'I2S2I_SD'}),
        ('esp32p4', {20: 'I2S2_BCK', 21: 'I2S2_WS', 22: 'I2S2O_SD', 24: 'I2S2I_SD', 23: 'I2S2_MCLK'}),
        ('esp32p4', {4: 'LP_I2S_BCK', 5: 'LP_I2S_WS', 6: 'LP_I2SI_SD'}),
    ],
)
def test_I2S_valid_bus_with_optional_clock(chip: str, pins: dict[int, str]) -> None:
    out = run_check({'chip': chip, **pins})

    assert not any(message.startswith('Error:') for message in out)


@pytest.mark.parametrize(
    'chip, function',
    [
        ('esp32c3', 'I2S0_SDA'),
        ('esp32s3', 'I2S0_CLK'),
        ('esp32p4', 'LP_I2S_CLK'),
        ('esp32', 'I2S0_SD'),
        ('esp32c3', 'I2S0_CLK'),
        ('esp32p4', 'LP_I2S_SD'),
    ],
)
def test_I2S_removed_signal_names(chip: str, function: str) -> None:
    esp = ESP(chip)

    assert not any(function in pins for peripheral in esp.peripherals for pins in peripheral.all_pins.values())


@pytest.mark.parametrize(
    'chip, mode, pins',
    [
        ('esp32', 'STD TX', {19: 'I2S0_BCK', 22: 'I2S0_WS', 23: 'I2S0O_SD'}),
        ('esp32', 'STD RX', {19: 'I2S0_BCK', 22: 'I2S0_WS', 23: 'I2S0I_SD'}),
        ('esp32s2', 'STD RX', {1: 'I2S0_BCK', 2: 'I2S0_WS', 3: 'I2S0I_SD'}),
        ('esp32c3', 'STD/TDM TX', {3: 'I2S_BCK', 10: 'I2S_WS', 1: 'I2SO_SD'}),
        ('esp32c3', 'STD/TDM RX', {3: 'I2S_BCK', 10: 'I2S_WS', 1: 'I2SI_SD'}),
        ('esp32c3', 'STD/TDM Full Duplex', {3: 'I2S_BCK', 10: 'I2S_WS', 1: 'I2SO_SD', 0: 'I2SI_SD'}),
    ],
)
def test_I2S_direction_modes(chip: str, mode: str, pins: dict[int, str]) -> None:
    out = run_check({'chip': chip, 'peripheral': {'I2S': {0: mode}}, **pins})

    assert out == ['All checks passed.']


@pytest.mark.parametrize(
    'chip, pins, missing, fmt',
    [
        ('esp32', {19: 'I2S0_BCK', 22: 'I2S0_WS', 23: 'I2S0O_SD'}, 'I2S0I_SD', 'STD'),
        ('esp32c3', {3: 'I2S_BCK', 10: 'I2S_WS', 1: 'I2SI_SD'}, 'I2SO_SD', 'STD/TDM'),
    ],
)
def test_I2S_full_duplex_is_default_and_notes_missing_data_line(
    chip: str, pins: dict[int, str], missing: str, fmt: str
) -> None:
    out = run_check({'chip': chip, **pins})

    assert not any(message.startswith('Error:') for message in out)
    assert (
        f'Note: {missing} is required for {fmt} Full Duplex mode. For a single data direction, '
        f'select {fmt} TX or {fmt} RX mode of peripheral I2S 0.'
    ) in out


def test_I2S_full_duplex_requires_a_data_line() -> None:
    out = run_check({'chip': 'esp32', 19: 'I2S0_BCK', 22: 'I2S0_WS'})

    assert (
        'Error: I2S0O_SD or I2S0I_SD is required for STD Full Duplex mode. Please assign at least one of them to I2S 0.'
    ) in out
    assert not any('Required function' in message for message in out)


def test_I2S_data_line_unused_in_single_direction_mode() -> None:
    out = run_check(
        {
            'chip': 'esp32',
            'peripheral': {'I2S': {0: 'STD TX'}},
            19: 'I2S0_BCK',
            22: 'I2S0_WS',
            23: 'I2S0O_SD',
            25: 'I2S0I_SD',
        }
    )

    assert 'Warning: I2S0I_SD is not used in STD TX mode of peripheral I2S 0.' in out
    assert not any(message.startswith('Error:') for message in out)


def test_I2S_low_power_is_rx_only() -> None:
    lp_i2s = ESP('esp32p4').get_peripheral('LPI2S')
    out = run_check({'chip': 'esp32p4', 7: 'LP_I2S_BCK', 8: 'LP_I2S_WS'})

    assert lp_i2s.supported_modes['0'] == ['STD/TDM RX', 'PDM RX']
    assert 'LP_I2SO_SD' not in lp_i2s.all_pins['0']
    assert 'Error: Required function LP_I2SI_SD from peripheral Low power I2S is not assigned to any pin.' in out


def test_I2S_mistyped_tx_unit_suggests_signal() -> None:
    out = run_check({'chip': 'esp32c3', 3: 'I2S_BCK', 10: 'I2S_WS', 11: 'I2S0_SD'})

    assert 'Error: Function I2S0_SD not found in peripheral I2S. Did you mean I2SO_SD or I2SI_SD?' in out


@pytest.mark.parametrize(
    'chip, function, suggestion',
    [
        ('esp32', 'I2S0_SD', 'I2S0O_SD or I2S0I_SD'),
        ('esp32s2', 'I2S0_SD', 'I2S0O_SD or I2S0I_SD'),
        ('esp32s3', 'I2S0_CLK', 'I2S0_BCK'),
        ('esp32s3', 'I2S1_SD', 'I2S1O_SD or I2S1I_SD'),
        ('esp32c3', 'I2S0_CLK', 'I2S_BCK'),
        ('esp32c6', 'I2S0_WS', 'I2S_WS'),
        ('esp32h2', 'I2S0_SDA', 'I2SO_SD or I2SI_SD'),
        ('esp32p4', 'I2S2_CLK', 'I2S2_BCK'),
        ('esp32p4', 'LP_I2S_CLK', 'LP_I2S_BCK'),
        ('esp32p4', 'LP_I2S_SD', 'LP_I2SI_SD'),
        ('esp32s31', 'I2S0_SD', 'I2S0O_SD or I2S0I_SD'),
    ],
)
def test_I2S_legacy_signal_suggests_current_name(chip: str, function: str, suggestion: str) -> None:
    out = run_check({'chip': chip, 4: function})

    assert any(
        message.startswith(f'Error: Function {function} not found') and message.endswith(f'Did you mean {suggestion}?')
        for message in out
    )


def test_I2S_requires_modes() -> None:
    with pytest.raises(ValueError, match='Peripheral I2S requires modes in the target definition.'):
        I2S(1, universal_pins=['I2S{count}_BCK', 'I2S{count}_WS', 'I2S{count}O_SD'])


@pytest.mark.parametrize(
    'chip, peripheral, instance, mode, pins, ws',
    [
        ('esp32', 'I2S', 0, 'PDM RX', {22: 'I2S0_WS', 23: 'I2S0I_SD'}, 'I2S0_WS'),
        ('esp32', 'I2S', 1, 'PDM TX', {22: 'I2S1_WS', 23: 'I2S1O_SD'}, 'I2S1_WS'),
        ('esp32c3', 'I2S', 0, 'PDM TX', {10: 'I2S_WS', 11: 'I2SO_SD', 12: 'I2SO_SD1'}, 'I2S_WS'),
        (
            'esp32s3',
            'I2S',
            0,
            'PDM RX',
            {5: 'I2S0_WS', 6: 'I2S0I_SD', 7: 'I2S0I_SD1', 8: 'I2S0I_SD2', 9: 'I2S0I_SD3'},
            'I2S0_WS',
        ),
        ('esp32s3', 'I2S', 0, 'PDM TX', {5: 'I2S0_WS', 6: 'I2S0O_SD', 7: 'I2S0O_SD1'}, 'I2S0_WS'),
        ('esp32p4', 'I2S', 0, 'PDM RX', {20: 'I2S0_WS', 21: 'I2S0I_SD', 22: 'I2S0I_SD1'}, 'I2S0_WS'),
        ('esp32p4', 'LPI2S', 0, 'PDM RX', {7: 'LP_I2S_WS', 8: 'LP_I2SI_SD'}, 'LP_I2S_WS'),
    ],
)
def test_I2S_pdm_mode_without_bck(
    chip: str, peripheral: str, instance: int, mode: str, pins: dict[int, str], ws: str
) -> None:
    out = run_check({'chip': chip, 'peripheral': {peripheral: {instance: mode}}, **pins})

    assert not any(message.startswith(('Error:', 'Warning:')) for message in out)
    assert any(message.startswith(f'Note: {ws} is used as the PDM clock in {mode} mode') for message in out)


@pytest.mark.parametrize(
    'chip, pins, ws',
    [
        ('esp32c3', {11: 'I2SO_SD'}, 'I2S_WS'),
        ('esp32c3', {11: 'I2SO_SD', 12: 'I2SO_SD1'}, 'I2S_WS'),
        ('esp32s3', {6: 'I2S0O_SD', 7: 'I2S0O_SD1'}, 'I2S0_WS'),
    ],
)
def test_I2S_pdm_tx_dac_output_without_clock(chip: str, pins: dict[int, str], ws: str) -> None:
    out = run_check({'chip': chip, 'peripheral': {'I2S': {0: 'PDM TX'}}, **pins})

    assert not any(message.startswith(('Error:', 'Warning:')) for message in out)
    assert any(message.startswith(f'Note: {ws} (PDM clock) is not assigned') for message in out)


@pytest.mark.parametrize(
    'chip, mode, pins, ws',
    [
        ('esp32', 'PDM TX', {23: 'I2S0O_SD'}, 'I2S0_WS'),
        ('esp32c3', 'PDM RX', {11: 'I2SI_SD'}, 'I2S_WS'),
    ],
)
def test_I2S_pdm_clock_required_without_dac_line_modes(chip: str, mode: str, pins: dict[int, str], ws: str) -> None:
    out = run_check({'chip': chip, 'peripheral': {'I2S': {0: mode}}, **pins})

    assert f'Error: Required function {ws} from peripheral I2S is not assigned to any pin.' in out
    assert not any('(PDM clock) is not assigned' in message for message in out)


def test_I2S_optional_ws_follows_mode() -> None:
    i2s = ESP('esp32c3').get_peripheral('I2S')

    assert 'I2S_WS' in i2s.required_pins('0')
    i2s.set_mode('0', 'PDM TX')
    assert 'I2S_WS' in i2s.optional_pins['0']
    assert 'I2S_WS' not in i2s.required_pins('0')
    i2s.set_mode('0', 'PDM RX')
    assert 'I2S_WS' not in i2s.optional_pins['0']
    assert 'I2S_WS' in i2s.required_pins('0')


def test_I2S_pdm_mode_warns_about_unused_signals() -> None:
    out = run_check(
        {
            'chip': 'esp32s3',
            'peripheral': {'I2S': {0: 'PDM TX'}},
            4: 'I2S0_BCK',
            5: 'I2S0_WS',
            6: 'I2S0O_SD',
            7: 'I2S0_MCLK',
            8: 'I2S0I_SD1',
        }
    )

    assert 'Warning: I2S0_BCK is not used in PDM TX mode of peripheral I2S 0.' in out
    assert 'Warning: I2S0_MCLK is not used in PDM TX mode of peripheral I2S 0.' in out
    assert 'Warning: I2S0I_SD1 is not used in PDM TX mode of peripheral I2S 0.' in out
    assert not any(message.startswith('Error:') for message in out)


@pytest.mark.parametrize(
    'chip, pins, extra',
    [
        ('esp32c3', {3: 'I2S_BCK', 10: 'I2S_WS', 1: 'I2SO_SD', 0: 'I2SI_SD', 4: 'I2SO_SD1'}, 'I2SO_SD1'),
        ('esp32s3', {4: 'I2S0_BCK', 5: 'I2S0_WS', 6: 'I2S0O_SD', 8: 'I2S0I_SD', 7: 'I2S0I_SD1'}, 'I2S0I_SD1'),
    ],
)
def test_I2S_extra_pdm_lines_unused_in_standard_mode(chip: str, pins: dict[int, str], extra: str) -> None:
    out = run_check({'chip': chip, **pins})

    assert f'Warning: {extra} is not used in STD/TDM Full Duplex mode of peripheral I2S 0.' in out
    assert not any(message.startswith('Error:') for message in out)


def test_I2S_extra_pdm_lines_only_on_i2s0() -> None:
    i2s = ESP('esp32s3').get_peripheral('I2S')

    assert 'I2S0I_SD3' in i2s.all_pins['0']
    assert not any('_SD1' in pin or '_SD3' in pin for pin in i2s.all_pins['1'])


@pytest.mark.parametrize(
    'chip, mode, supported',
    [
        ('esp32', 'STD/TDM Full Duplex', "['STD Full Duplex', 'STD TX', 'STD RX', 'PDM TX', 'PDM RX']"),
        ('esp32c3', 'PDM Full Duplex', "['STD/TDM Full Duplex', 'STD/TDM TX', 'STD/TDM RX', 'PDM TX', 'PDM RX']"),
        ('esp32s2', 'PDM TX', "['STD Full Duplex', 'STD TX', 'STD RX']"),
    ],
)
def test_I2S_unsupported_mode(chip: str, mode: str, supported: str) -> None:
    out = run_check({'chip': chip, 'peripheral': {'I2S': {0: mode}}})

    assert any(f'Mode {mode} is not supported for I2S 0. Supported modes: {supported}' in message for message in out)


def test_SPI_modes() -> None:
    config = """
    chip: esp32

    peripheral:
        SPI:
            HSPI: QSPI

    2:  HSPIWP
    4:  HSPIHD
    12: HSPIQ
    13: HSPID
    14: HSPICLK
    15: HSPICS0
    """
    out = run(config)
    assert 'Error' not in out


@pytest.mark.parametrize('mode', ['1', '4'])
def test_SDIO_mode(mode: str) -> None:
    config = f"""
    chip: esp32

    peripheral:
        SDIO:
            0: {mode}

    6:  SDIO0_CLK
    7:  SDIO0_DATA0
    8:  SDIO0_DATA1
    9:  SDIO0_DATA2
    10: SDIO0_DATA3
    11: SDIO0_CMD
    """
    out = '\n'.join(run(config))
    assert 'Error' not in out


def test_SDIO_mode_missing_pins() -> None:
    config = """
    chip: esp32

    peripheral:
        SDIO:
            0: 4

    6:  SDIO0_CLK
    7:  SDIO0_DATA0
    11: SDIO0_CMD
    """
    out = '\n'.join(run(config))
    for pin in ['SDIO0_DATA1', 'SDIO0_DATA2', 'SDIO0_DATA3']:
        assert f'Error: Required function {pin} from peripheral SDIO is not assigned to any pin.' in out


def test_soc_not_found() -> None:
    config = """
    chip: esp32
    soc: foo
    """
    with pytest.raises(SystemExit) as exc_info:
        run(config)
    assert 'Error: SoC "foo" is not supported variant of esp32. Supported SoCs: ' in exc_info.value.args[0]


@pytest.mark.parametrize('soc, nc_pins', [('ESP32-PICO-V3', [16, 17, 18, 23]), ('ESP32-D0WD-V3', [20])])
def test_soc_filter_gpios(soc: str, nc_pins: list[int]) -> None:
    config = f"""
    chip: esp32
    soc: {soc}
    """
    for pin in nc_pins:
        config += f'\n    {pin}: ADC1_CH0'
    out = run(config)
    for pin in nc_pins:
        assert f'Error: Pin {pin} not found for esp32({soc}).' in out


def test_flash_pin_reuse() -> None:
    config = """
    chip: esp32
    soc: ESP32-PICO-V3
    6: U1CTS
    """
    out = run(config)
    assert (
        'Warning: Pin 6 has been used multiple times, reusing pins is not recommended. '
        'Assigned functions: FLASH/PSRAM, U1CTS' in out
    )


def test_sdmmc() -> None:
    config = """
    chip: esp32s3
    peripheral:
        SDMMC:
            1: 4
    0: SDHOST_CCLK_1
    1: SDHOST_CCMD_1
    2: SDHOST_CDATA_10
    3: SDHOST_CDATA_11
    4: SDHOST_CDATA_12
    5: SDHOST_CDATA_13
    """
    out = run(config)
    assert 'Error' not in ''.join(out)
    for idx, pin in enumerate(['CCMD_1', 'CDATA_10', 'CDATA_11', 'CDATA_12', 'CDATA_13']):
        assert f'Note: Function SDHOST_{pin} requires 10k pull-up resistor on pin GPIO{idx + 1}.' in out


def test_reuse_debug_pins() -> None:
    config = """
    chip: esp32s3
    19: OUTPUT  # USB_D+
    39: OUTPUT  # MTCK (JTAG)
    43: OUTPUT  # U0TXD (Serial)
    """
    out = '\n'.join(run(config))
    assert 'Error' not in out
    assert 'Warning: Pin 19 is reserved for JTAG debugging or USB.' in out
    assert 'Warning: Pin 39 is reserved for JTAG debugging or USB.' in out
    assert 'Warning: Pin 43 is reserved for serial debug/programming.' in out


def test_allow_one_way_uart() -> None:
    config = """
    chip: esp32
    1: U0RXD
    """
    out = '\n'.join(run(config))
    assert 'Error' not in out
    assert (
        'Note: U0TXD is missing. The chip will be able to only receive data via UART in the current configuration.'
        in out
    )


def test_uart_no_rx_tx() -> None:
    """Assing only DTR and expect error for missing RXD or TXD"""
    config = """
    chip: esp32
    1: U0DTR
    """
    out = '\n'.join(run(config))
    assert 'Error: U0RXD or U0TXD is required for UART0.' in out


def test_allow_one_way_spi() -> None:
    config = """
    chip: esp32
    1: HSPIQ
    2: HSPICLK
    """
    out = '\n'.join(run(config))
    assert 'Error' not in out
    assert 'Note: HSPID is required for Full Duplex Single SPI mode.' in out


def test_spi_no_q_d() -> None:
    config = """
    chip: esp32
    1: HSPICLK
    """
    out = '\n'.join(run(config))
    assert 'Error: HSPIQ or HSPID is required for Single SPI mode.' in out


def test_lcd_24bit_master_tx() -> None:
    """Test LCD with 24-bit Master TX Mode"""
    config = """
    chip: esp32p4
    peripheral:
        LCDCAM:
            LCD: 24 bit - Master TX Mode
    16: LCD_PCLK
    17: LCD_CD
    18: LCD_CS
    19: LCD_VSYNC
    20: LCD_HSYNC
    21: LCD_DE
    """
    # Add 24 data pins (LCD has 24 channels)
    for i in range(24):
        config += f'\n    {22 + i}: LCD_DATA{i}'
    result = run(config)
    assert 'Error' not in '\n'.join(result)


def test_cam_16bit_slave_rx() -> None:
    """Test CAM with 16-bit Slave RX Mode"""
    config = """
    chip: esp32p4
    peripheral:
        LCDCAM:
            CAM: 16 bit - Slave RX Mode
    16: CAM_PCLK
    17: CAM_VSYNC
    18: CAM_HSYNC
    19: CAM_DE
    """
    # Add 16 data pins (CAM has 16 channels)
    for i in range(16):
        config += f'\n    {20 + i}: CAM_DATA{i}'
    result = run(config)
    assert 'Error' not in '\n'.join(result)


@pytest.mark.parametrize('data_width', ['1', '2', '4', '8', '16'])
def test_parlio_data_width(data_width: str) -> None:
    """Test PARLIO with different data widths (TX-only mode)"""
    config = f"""
    chip: esp32p4
    peripheral:
        PARLIO:
            0: {data_width}
    16: PARL_TX_CLK_IN
    17: PARL_TX_CLK_OUT
    """
    # Add data pins based on width (pins are DATA0, DATA1, etc.)
    for i in range(int(data_width)):
        config += f'\n    {18 + i}: PARL_TX_DATA{i}'
    result = run(config)
    assert 'Error' not in '\n'.join(result)


def test_parlio_rx_only() -> None:
    """Test PARLIO in RX-only mode"""
    config = """
    chip: esp32p4
    peripheral:
        PARLIO:
            0: 4
    16: PARL_RX_CLK_IN
    17: PARL_RX_CLK_OUT
    18: PARL_RX_DATA0
    19: PARL_RX_DATA1
    20: PARL_RX_DATA2
    21: PARL_RX_DATA3
    """
    result = run(config)
    assert 'Error' not in '\n'.join(result)


def test_parlio_duplex() -> None:
    """Test PARLIO in duplex mode (both TX and RX)"""
    config = """
    chip: esp32p4
    peripheral:
        PARLIO:
            0: 4
    16: PARL_TX_CLK_IN
    17: PARL_TX_CLK_OUT
    18: PARL_TX_DATA0
    19: PARL_TX_DATA1
    20: PARL_TX_DATA2
    21: PARL_TX_DATA3
    22: PARL_RX_CLK_IN
    23: PARL_RX_CLK_OUT
    24: PARL_RX_DATA0
    25: PARL_RX_DATA1
    26: PARL_RX_DATA2
    27: PARL_RX_DATA3
    """
    result = run(config)
    assert 'Error' not in '\n'.join(result)


def test_parlio_no_direction() -> None:
    """Test PARLIO error when no TX or RX pins are assigned"""
    config = """
    chip: esp32p4
    peripheral:
        PARLIO:
            0: 4
    16: PARL_TX_CLK_OUT
    """
    out = '\n'.join(run(config))
    assert 'Error: At least one PARL_TX_DATA pin is required when using TX mode for PARLIO.' in out


def test_esp32_emac_rmii_external_clk() -> None:
    """Test valid EMAC RMII external CLK mode configuration"""
    config = """
    chip: esp32
    peripheral:
        EMAC:
            0: RMII external CLK
    0: EMAC_TX_CLK
    21: EMAC_TX_EN
    19: EMAC_TXD0
    22: EMAC_TXD1
    27: EMAC_RX_DV
    25: EMAC_RXD0
    26: EMAC_RXD1
    12: EMAC_MDC
    15: EMAC_MDIO
    """
    result = run(config)
    assert 'Error' not in '\n'.join(result)


def test_esp32_emac_rmii_internal_clk() -> None:
    """Test valid EMAC RMII internal CLK mode configuration"""
    config = """
    chip: esp32
    peripheral:
        EMAC:
            0: RMII internal CLK
    0: EMAC_TX_CLK
    21: EMAC_TX_EN
    19: EMAC_TXD0
    22: EMAC_TXD1
    27: EMAC_RX_DV
    25: EMAC_RXD0
    26: EMAC_RXD1
    16: EMAC_CLK_OUT
    12: EMAC_MDC
    15: EMAC_MDIO
    """
    result = run(config)
    assert 'Error' not in '\n'.join(result)


def test_esp32_emac_mii_valid() -> None:
    """Test valid EMAC MII mode configuration"""
    config = """
    chip: esp32
    peripheral:
        EMAC:
            0: MII
    0: EMAC_TX_CLK
    5: EMAC_RX_CLK
    21: EMAC_TX_EN
    19: EMAC_TXD0
    22: EMAC_TXD1
    14: EMAC_TXD2
    12: EMAC_TXD3
    13: EMAC_RX_ER
    27: EMAC_RX_DV
    25: EMAC_RXD0
    26: EMAC_RXD1
    1: EMAC_RXD2
    15: EMAC_RXD3
    4: EMAC_TX_ER
    16: EMAC_MDC
    17: EMAC_MDIO
    18: EMAC_CRS
    20: EMAC_COL
    """
    result = run(config)
    assert 'Error' not in '\n'.join(result)


def test_esp32_emac_mii_with_universal_pins() -> None:
    """Test EMAC MII mode with universal pins (MDC, MDIO, CRS, COL)"""
    config = """
    chip: esp32
    peripheral:
        EMAC:
            0: MII
    0: EMAC_TX_CLK
    5: EMAC_RX_CLK
    21: EMAC_TX_EN
    19: EMAC_TXD0
    22: EMAC_TXD1
    14: EMAC_TXD2
    12: EMAC_TXD3
    13: EMAC_RX_ER
    27: EMAC_RX_DV
    25: EMAC_RXD0
    26: EMAC_RXD1
    1: EMAC_RXD2
    15: EMAC_RXD3
    4: EMAC_TX_ER
    2: EMAC_MDC
    3: EMAC_MDIO
    7: EMAC_CRS
    8: EMAC_COL
    """
    result = run(config)
    assert 'Error' not in '\n'.join(result)


def test_esp32_emac_rmii_internal_clk_missing_clk_out() -> None:
    """Test EMAC RMII internal CLK mode without CLK_OUT pin"""
    config = """
    chip: esp32
    peripheral:
        EMAC:
            0: RMII internal CLK
    0: EMAC_TX_CLK
    21: EMAC_TX_EN
    19: EMAC_TXD0
    22: EMAC_TXD1
    27: EMAC_RX_DV
    25: EMAC_RXD0
    26: EMAC_RXD1
    2: EMAC_MDC
    3: EMAC_MDIO
    """
    out = '\n'.join(run(config))
    assert 'Error: Required function EMAC_CLK_OUT from peripheral EMAC is not assigned to any pin.' in out


def test_esp32_emac_rmii_wrong_data_pin() -> None:
    """ESP32 RMII with wrong data pin assignment"""
    config = """
    chip: esp32
    peripheral:
        EMAC:
            0: RMII external CLK
    0: EMAC_TX_CLK
    21: EMAC_TX_EN
    4: EMAC_TXD0
    22: EMAC_TXD1
    27: EMAC_RX_DV
    25: EMAC_RXD0
    26: EMAC_RXD1
    """
    out = '\n'.join(run(config))
    assert 'Error: Pin 4 does not support function EMAC_TXD0.' in out


def test_esp32_emac_mii_missing_mdc_mdio() -> None:
    """ESP32 MII mode missing MDC/MDIO - error case from documentation"""
    config = """
    chip: esp32
    peripheral:
        EMAC:
            0: MII
    0: EMAC_TX_CLK
    5: EMAC_RX_CLK
    21: EMAC_TX_EN
    19: EMAC_TXD0
    22: EMAC_TXD1
    14: EMAC_TXD2
    12: EMAC_TXD3
    13: EMAC_RX_ER
    27: EMAC_RX_DV
    25: EMAC_RXD0
    26: EMAC_RXD1
    1: EMAC_RXD2
    15: EMAC_RXD3
    4: EMAC_TX_ER
    """
    out = '\n'.join(run(config))
    # MDC and MDIO are required for PHY management
    assert 'Error: Required function EMAC_MDC from peripheral EMAC is not assigned to any pin.' in out
    assert 'Error: Required function EMAC_MDIO from peripheral EMAC is not assigned to any pin.' in out


def test_esp32p4_emac_rmii_valid() -> None:
    """Test valid EMAC RMII mode configuration"""
    config = """
    chip: esp32p4
    peripheral:
        EMAC:
            0: RMII external CLK
    28: EMAC_RX_DV
    29: EMAC_RXD0
    30: EMAC_RXD1
    33: EMAC_TX_EN
    34: EMAC_TXD0
    35: EMAC_TXD1
    32: EMAC_RMII_CLK
    15: EMAC_MDIO
    14: EMAC_MDC
    """
    result = run(config)
    assert 'Error' not in '\n'.join(result)


def test_esp32p4_emac_mii_valid() -> None:
    """Test valid EMAC MII mode configuration"""
    config = """
    chip: esp32p4
    peripheral:
        EMAC:
            0: MII
    28: EMAC_RX_DV
    29: EMAC_RXD0
    30: EMAC_RXD1
    31: EMAC_RX_ER
    33: EMAC_TX_EN
    34: EMAC_TXD0
    35: EMAC_TXD1
    36: EMAC_TX_ER
    32: EMAC_TX_CLK
    17: EMAC_RX_CLK
    18: EMAC_TXD2
    19: EMAC_TXD3
    20: EMAC_RXD2
    21: EMAC_RXD3
    12: EMAC_MDC
    15: EMAC_MDIO
    14: EMAC_CRS
    13: EMAC_COL
    """
    result = run(config)
    assert 'Error' not in '\n'.join(result)


def test_esp32p4_emac_rmii_missing_pins() -> None:
    """Test EMAC RMII mode with missing required pins"""
    config = """
    chip: esp32p4
    peripheral:
        EMAC:
            0: RMII external CLK
    28: EMAC_RX_DV
    29: EMAC_RXD0
    33: EMAC_TX_EN
    """
    out = '\n'.join(run(config))
    # Should complain about missing required pins
    for pin in ['EMAC_MDIO', 'EMAC_MDC', 'EMAC_RMII_CLK', 'EMAC_RXD1', 'EMAC_TXD0', 'EMAC_TXD1']:
        assert f'Error: Required function {pin} from peripheral EMAC is not assigned to any pin.' in out


def test_esp32p4_emac_mii_missing_pins() -> None:
    """Test EMAC MII mode with missing required pins"""
    config = """
    chip: esp32p4
    peripheral:
        EMAC:
            0: MII
    28: EMAC_RX_DV
    29: EMAC_RXD0
    30: EMAC_RXD1
    33: EMAC_TX_EN
    34: EMAC_TXD0
    35: EMAC_TXD1
    """
    out = '\n'.join(run(config))
    # Should complain about missing MII-specific pins
    for pin in ['EMAC_RX_CLK', 'EMAC_TXD2', 'EMAC_TXD3', 'EMAC_RXD2', 'EMAC_RXD3']:
        assert f'Error: Required function {pin} from peripheral EMAC is not assigned to any pin.' in out


def test_esp32p4_emac_invalid_mode() -> None:
    """Test EMAC with invalid mode"""
    config = """
    chip: esp32p4
    peripheral:
        EMAC:
            0: InvalidMode
    """
    out = run(config)
    assert 'Error: Mode InvalidMode is not supported for EMAC 0.' in ''.join(out)


def test_esp32p4_emac_rmii_internal_clk_loopback() -> None:
    """ESP32-P4 RMII with internal 50 MHz clock and loopback"""
    config = """
    chip: esp32p4
    peripheral:
        EMAC:
            0: RMII internal CLK
    23: EMAC_REF_50M_CLK
    32: EMAC_RMII_CLK
    40: EMAC_TX_EN
    41: EMAC_TXD0
    42: EMAC_TXD1
    45: EMAC_RX_DV
    46: EMAC_RXD0
    47: EMAC_RXD1
    48: EMAC_RX_ER
    16: EMAC_MDC
    17: EMAC_MDIO
    """
    result = '\n'.join(run(config))
    assert (
        'Note: REF_50M_CLK has to be looped back on PCB to EMAC_RMII_CLK when using RMII with internal clock.' in result
    )
    assert 'Error' not in result


def test_esp32p4_emac_rmii_invalid_ref_clk_pin() -> None:
    """ESP32-P4 RMII with invalid REF_CLK pin"""
    config = """
    chip: esp32p4
    peripheral:
        EMAC:
            0: RMII external CLK
    33: EMAC_RMII_CLK
    40: EMAC_TX_EN
    34: EMAC_TXD0
    35: EMAC_TXD1
    28: EMAC_RX_DV
    29: EMAC_RXD0
    30: EMAC_RXD1
    31: EMAC_RX_ER
    """
    out = '\n'.join(run(config))
    # EMAC_RMII_CLK can only be on GPIO32, GPIO44, or GPIO50; GPIO33 is not allowed
    assert 'Error: Pin 33 does not support function EMAC_RMII_CLK.' in out


def test_esp32s31_target_definition() -> None:
    esp = ESP('esp32s31')

    assert len(esp.gpios) == 60
    assert 29 not in esp.gpios
    assert 41 not in esp.gpios
    assert [soc.mpn for soc in esp.soc_list] == ['ESP32-S31NRV16', 'ESP32-S31NRV32']
    assert 'DAC_CH0' in esp.gpios[4].functions
    assert 'TOUCH_CH13' in esp.gpios[19].functions
    assert 'ADC1_CH0_N' in esp.gpios[42].functions
    assert 'ADC1_CH3_P' in esp.gpios[49].functions
    assert 'ADC2_CH0_N' in esp.gpios[50].functions
    assert 'ADC2_CH3_P' in esp.gpios[57].functions
    assert 'ANA_COMP0_PAD3' in esp.gpios[40].functions

    esp.set_soc('ESP32-S31NRV16')
    for pin in (26, 27, 28, 30, 31, 32):
        assert esp.gpios[pin].assigned_functions == ['FLASH/PSRAM']


def test_esp32s31_valid_fixed_pin_assignment() -> None:
    config = """
    chip: esp32s31
    4: DAC_CH0
    42: ADC1_CH0_N
    43: ADC1_CH0_P
    58: U0TXD
    """

    assert not any(message.startswith('Error:') for message in run(config))


def test_esp32s31_emac_mii_valid() -> None:
    config = """
    chip: esp32s31
    peripheral:
        EMAC:
            0: MII
    2: EMAC_RX_ER
    3: EMAC_TX_CLK
    4: EMAC_MDC
    5: EMAC_MDIO
    6: EMAC_CRS
    7: EMAC_COL
    8: EMAC_TXD0
    9: EMAC_TXD1
    10: EMAC_TXD2
    11: EMAC_TXD3
    12: EMAC_TX_EN
    14: EMAC_RX_CLK
    15: EMAC_RX_DV
    16: EMAC_RXD3
    17: EMAC_RXD2
    18: EMAC_RXD1
    19: EMAC_RXD0
    """

    assert not any(message.startswith('Error:') for message in run(config))


def test_analog_comparator_required_inputs() -> None:
    h2_out = run(
        """
        chip: esp32h2
        10: ANA_COMP0_PAD0
        """
    )
    assert (
        'Error: Required function ANA_COMP0_PAD1 from peripheral Analog PAD Voltage Comparator '
        'is not assigned to any pin.' in h2_out
    )

    s31_out = run(
        """
        chip: esp32s31
        37: ANA_COMP0_PAD0
        """
    )
    assert (
        'Error: At least one of ANA_COMP0_PAD1, ANA_COMP0_PAD2, ANA_COMP0_PAD3 '
        'is required for peripheral Analog PAD Voltage Comparator 0.' in s31_out
    )

    valid_s31_out = run(
        """
        chip: esp32s31
        38: ANA_COMP0_PAD1
        """
    )
    assert not any(message.startswith('Error:') for message in valid_s31_out)


@pytest.mark.parametrize('chip', [chip for chip in SUPPORTED_CHIPS if 'TWAI' in ESP(chip).config['peripheral']])
def test_TWAI_only_rx_tx_required(chip: str) -> None:
    twai = ESP(chip).get_peripheral('TWAI')
    instance = twai.instances[0]
    rx, tx = (next(pin for pin in twai.all_pins[instance] if pin.endswith(signal)) for signal in ('_RX', '_TX'))

    out = run_check({'chip': chip, 4: rx, 5: tx})

    assert sorted(twai.required_pins(instance)) == sorted([rx, tx])
    assert not any(message.startswith('Error:') for message in out)


@pytest.mark.parametrize(
    'chip, signals',
    [
        ('esp32', 8),
        ('esp32s2', 4),
        ('esp32s3', 4),
        ('esp32c3', 2),
        ('esp32c6', 2),
        ('esp32h2', 2),
        ('esp32p4', 4),
        ('esp32s31', 4),
    ],
)
def test_RMT_signals_match_trm(chip: str, signals: int) -> None:
    rmt = ESP(chip).get_peripheral('RMT')
    expected = {f'RMT_SIG_{direction}{i}' for direction in ('IN', 'OUT') for i in range(signals)}

    assert set(chain.from_iterable(rmt.all_pins.values())) == expected
    out = run_check({'chip': chip, 4: f'RMT_SIG_OUT{signals - 1}', 5: f'RMT_SIG_IN{signals - 1}'})
    assert not any(message.startswith('Error:') for message in out)


@pytest.mark.parametrize(
    'chip, function, suggestion',
    [
        ('esp32c3', 'RMT0_TX', 'RMT_SIG_OUT0'),
        ('esp32c3', 'RMT1_RX', 'RMT_SIG_IN1'),
        ('esp32h2', 'TWAI_RX', 'TWAI0_RX'),
        ('esp32h2', 'TWAI_STANDBY', 'TWAI0_STANDBY'),
        ('esp32c6', 'TWAI_TX', 'TWAI0_TX or TWAI1_TX'),
        ('esp32s3', 'TWAI0_RX', 'TWAI_RX'),
    ],
)
def test_renamed_signal_suggests_current_name(chip: str, function: str, suggestion: str) -> None:
    out = run_check({'chip': chip, 4: function})

    assert any(
        message.startswith(f'Error: Function {function} not found') and message.endswith(f'Did you mean {suggestion}?')
        for message in out
    )


def test_targets() -> None:
    """Test the targets command"""
    runner = CliRunner()
    result = runner.invoke(cast(Command, espins_cli), ['targets'])
    assert result.exit_code == 0
    for chip in SUPPORTED_CHIPS:
        assert chip in result.output

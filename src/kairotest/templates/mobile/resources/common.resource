*** Settings ***
Library    AppiumLibrary

*** Keywords ***
Open The App
    # ${REMOTE_URL} and &{CAPABILITIES} are provided by kairotest
    Open Application    ${REMOTE_URL}    &{CAPABILITIES}

Wait And Click
    [Arguments]    ${locator}    ${timeout}=30s
    Wait Until Element Is Visible    ${locator}    timeout=${timeout}
    Click Element                    ${locator}

*** Settings ***
Resource        ../resources/common.resource
Suite Setup     Open The App
Suite Teardown  Close Application

*** Test Cases ***
Login_Valid
    # Adapt to your application's screens
    Wait Until Element Is Visible    xpath=//*[@text="Sign in"]    timeout=30s

*** Settings ***
Resource        ../resources/common.resource
Test Setup      Open The Site
Test Teardown   Close Browser

*** Test Cases ***
Login_Valid
    Sign In    ${USERNAME}    ${PASSWORD}
    Get Text    css=#home h1    ==    Dashboard

Login_Invalid
    Sign In    ${USERNAME}    wrong_password
    Get Text    id=error    ==    Invalid credentials

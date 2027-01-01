*** Settings ***
Resource        ../resources/common.resource
Test Setup      Open The Site
Test Teardown   Close Browser

*** Test Cases ***
Product_Search
    Sign In    ${USERNAME}    ${PASSWORD}
    Fill Text    id=search    key
    Click        id=search_button
    Get Element Count    css=.result    ==    1
    Get Text    css=.result    ==    Keyboard

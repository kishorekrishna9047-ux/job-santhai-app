package com.jobsanthai.dto;

import jakarta.validation.constraints.NotBlank;

public class ChatMessageRequest {
    private Long sessionId;

    @NotBlank(message = "Message cannot be empty")
    private String message;

    private String language = "en";

    public Long getSessionId() { return sessionId; }
    public void setSessionId(Long sessionId) { this.sessionId = sessionId; }

    public String getMessage() { return message; }
    public void setMessage(String message) { this.message = message; }

    public String getLanguage() { return language; }
    public void setLanguage(String language) { this.language = language; }
}

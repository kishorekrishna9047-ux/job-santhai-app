package com.jobsanthai.dto;

import java.time.Instant;

public class ChatMessageDto {
    private Long id;
    private String sender;
    private String messageText;
    private String language;
    private Instant createdAt;

    public ChatMessageDto(Long id, String sender, String messageText, String language, Instant createdAt) {
        this.id = id;
        this.sender = sender;
        this.messageText = messageText;
        this.language = language;
        this.createdAt = createdAt;
    }

    public Long getId() { return id; }
    public String getSender() { return sender; }
    public String getMessageText() { return messageText; }
    public String getLanguage() { return language; }
    public Instant getCreatedAt() { return createdAt; }
}

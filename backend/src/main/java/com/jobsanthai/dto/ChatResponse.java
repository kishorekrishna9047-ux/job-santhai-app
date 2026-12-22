package com.jobsanthai.dto;

import java.util.List;

public class ChatResponse {
    private Long sessionId;
    private String language;
    private String currentStep;
    private boolean profileComplete;
    private boolean awaitingApplyConfirmation;
    private boolean applyConfirmed;
    private String botReply;
    private List<ChatMessageDto> messages;
    private CandidateProfileDto profile;

    public Long getSessionId() { return sessionId; }
    public void setSessionId(Long sessionId) { this.sessionId = sessionId; }

    public String getLanguage() { return language; }
    public void setLanguage(String language) { this.language = language; }

    public String getCurrentStep() { return currentStep; }
    public void setCurrentStep(String currentStep) { this.currentStep = currentStep; }

    public boolean isProfileComplete() { return profileComplete; }
    public void setProfileComplete(boolean profileComplete) { this.profileComplete = profileComplete; }

    public boolean isAwaitingApplyConfirmation() { return awaitingApplyConfirmation; }
    public void setAwaitingApplyConfirmation(boolean awaitingApplyConfirmation) { this.awaitingApplyConfirmation = awaitingApplyConfirmation; }

    public boolean isApplyConfirmed() { return applyConfirmed; }
    public void setApplyConfirmed(boolean applyConfirmed) { this.applyConfirmed = applyConfirmed; }

    public String getBotReply() { return botReply; }
    public void setBotReply(String botReply) { this.botReply = botReply; }

    public List<ChatMessageDto> getMessages() { return messages; }
    public void setMessages(List<ChatMessageDto> messages) { this.messages = messages; }

    public CandidateProfileDto getProfile() { return profile; }
    public void setProfile(CandidateProfileDto profile) { this.profile = profile; }
}

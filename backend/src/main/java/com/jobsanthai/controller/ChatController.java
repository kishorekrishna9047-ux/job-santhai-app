package com.jobsanthai.controller;

import com.jobsanthai.dto.ChatMessageRequest;
import com.jobsanthai.dto.ChatResponse;
import com.jobsanthai.dto.ChatStartRequest;
import com.jobsanthai.service.ChatService;
import jakarta.validation.Valid;
import org.springframework.http.ResponseEntity;
import org.springframework.security.core.Authentication;
import org.springframework.web.bind.annotation.*;

@RestController
@RequestMapping("/api/chat")
public class ChatController {

    private final ChatService chatService;

    public ChatController(ChatService chatService) {
        this.chatService = chatService;
    }

    @PostMapping("/start")
    public ResponseEntity<ChatResponse> startChat(
            Authentication authentication,
            @RequestBody(required = false) ChatStartRequest request) {
        String lang = request != null ? request.getLanguage() : null;
        return ResponseEntity.ok(chatService.startChat(authentication.getName(), lang));
    }

    @PostMapping("/message")
    public ResponseEntity<ChatResponse> sendMessage(
            Authentication authentication,
            @Valid @RequestBody ChatMessageRequest request) {
        return ResponseEntity.ok(chatService.processMessage(authentication.getName(), request));
    }
}

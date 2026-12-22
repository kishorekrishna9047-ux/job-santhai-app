package com.jobsanthai.controller;

import com.fasterxml.jackson.databind.JsonNode;
import com.fasterxml.jackson.databind.ObjectMapper;
import com.jobsanthai.dto.ChatMessageRequest;
import com.jobsanthai.dto.RegisterRequest;
import org.junit.jupiter.api.Test;
import org.springframework.beans.factory.annotation.Autowired;
import org.springframework.boot.test.autoconfigure.web.servlet.AutoConfigureMockMvc;
import org.springframework.boot.test.context.SpringBootTest;
import org.springframework.http.MediaType;
import org.springframework.test.context.ActiveProfiles;
import org.springframework.test.web.servlet.MockMvc;
import org.springframework.test.web.servlet.MvcResult;

import static org.junit.jupiter.api.Assertions.*;
import static org.springframework.test.web.servlet.request.MockMvcRequestBuilders.get;
import static org.springframework.test.web.servlet.request.MockMvcRequestBuilders.post;
import static org.springframework.test.web.servlet.result.MockMvcResultMatchers.*;

@SpringBootTest
@AutoConfigureMockMvc
@ActiveProfiles("test")
class ApplicationControllerTest {

    @Autowired
    private MockMvc mockMvc;

    @Autowired
    private ObjectMapper objectMapper;

    @Test
    void applyAllWithConfirmationAndSkipDuplicatesWorks() throws Exception {
        RegisterRequest reg = new RegisterRequest();
        reg.setName("Meena");
        reg.setEmail("meena.apply@example.com");
        reg.setPassword("pass123");
        reg.setPreferredLanguage("en");

        MvcResult regRes = mockMvc.perform(post("/api/auth/register")
                        .contentType(MediaType.APPLICATION_JSON)
                        .content(objectMapper.writeValueAsString(reg)))
                .andExpect(status().isCreated())
                .andReturn();

        String token = objectMapper.readTree(regRes.getResponse().getContentAsString()).get("token").asText();

        MvcResult startRes = mockMvc.perform(post("/api/chat/start")
                        .header("Authorization", "Bearer " + token)
                        .contentType(MediaType.APPLICATION_JSON)
                        .content("{\"language\":\"en\"}"))
                .andExpect(status().isOk())
                .andReturn();

        long sessionId = objectMapper.readTree(startRes.getResponse().getContentAsString()).get("sessionId").asLong();

        for (String ans : new String[]{"Java Developer", "Trichy", "Java, Spring Boot", "Fresher", "full-time", "18000"}) {
            ChatMessageRequest req = new ChatMessageRequest();
            req.setSessionId(sessionId);
            req.setMessage(ans);
            req.setLanguage("en");
            mockMvc.perform(post("/api/chat/message")
                            .header("Authorization", "Bearer " + token)
                            .contentType(MediaType.APPLICATION_JSON)
                            .content(objectMapper.writeValueAsString(req)))
                    .andExpect(status().isOk());
        }

        // User says "apply pannunga" -> bot asks confirmation
        ChatMessageRequest applyIntent = new ChatMessageRequest();
        applyIntent.setSessionId(sessionId);
        applyIntent.setMessage("apply pannunga");
        applyIntent.setLanguage("en");
        mockMvc.perform(post("/api/chat/message")
                        .header("Authorization", "Bearer " + token)
                        .contentType(MediaType.APPLICATION_JSON)
                        .content(objectMapper.writeValueAsString(applyIntent)))
                .andExpect(status().isOk())
                .andExpect(jsonPath("$.awaitingApplyConfirmation").value(true));

        // User confirms "yes"
        ChatMessageRequest confirm = new ChatMessageRequest();
        confirm.setSessionId(sessionId);
        confirm.setMessage("yes");
        confirm.setLanguage("en");
        mockMvc.perform(post("/api/chat/message")
                        .header("Authorization", "Bearer " + token)
                        .contentType(MediaType.APPLICATION_JSON)
                        .content(objectMapper.writeValueAsString(confirm)))
                .andExpect(status().isOk())
                .andExpect(jsonPath("$.applyConfirmed").value(true));

        // First apply-all: applies to 5
        mockMvc.perform(post("/api/applications/apply-all")
                        .header("Authorization", "Bearer " + token)
                        .contentType(MediaType.APPLICATION_JSON)
                        .content("{\"language\":\"en\"}"))
                .andExpect(status().isOk())
                .andExpect(jsonPath("$.appliedCount").value(5))
                .andExpect(jsonPath("$.skippedCount").value(0));

        // Second apply-all: skips 5
        mockMvc.perform(post("/api/applications/apply-all")
                        .header("Authorization", "Bearer " + token)
                        .contentType(MediaType.APPLICATION_JSON)
                        .content("{\"language\":\"en\"}"))
                .andExpect(status().isOk())
                .andExpect(jsonPath("$.appliedCount").value(0))
                .andExpect(jsonPath("$.skippedCount").value(5));

        // Suggested jobs now marked alreadyApplied = true
        MvcResult jobsRes = mockMvc.perform(get("/api/jobs/suggested")
                        .header("Authorization", "Bearer " + token))
                .andExpect(status().isOk())
                .andReturn();
        JsonNode jobs = objectMapper.readTree(jobsRes.getResponse().getContentAsString());
        assertTrue(jobs.get(0).get("alreadyApplied").asBoolean());
    }
}
